extends RefCounted
class_name GeometriaPista

## Funções de geometria partilhadas pelo gerador aleatório e pela Pista:
## curva -> linha central -> bordas, e validação (curvas apertadas, troços colados).
## Tudo estático e sem cenas nem física.

const ESPACAMENTO := 10.0             # px entre pontos da linha central amostrada
const AMOSTRA_PROXIMIDADE := 5        # compara 1 em cada N pontos da linha central
const MARGEM_CURVA := 30.0            # px acima de metade da largura
const INTERVALO_BAKE := 2.0           # px entre pontos da curva «cozida» (precisão da amostragem)
const TENSAO_SPLINE := 0.33           # comprimento dos handles / distância ao vizinho
const PASSO_CURVATURA := 3            # raio de curvatura medido entre pontos i-3, i, i+3
const MARGEM_PROXIMIDADE := 20.0      # px acima da largura, entre troços distantes
const FRACAO_CANTO := 0.5             # cantos de uma poligonal: corte máx. como fração do troço mais curto
const CORTE_CANTO_MAX := 200.0        # px, corte máx. de cada canto (retas longas ficam retas)
const RELAX_MARGEM := 1.0             # px acima do limiar de `problemas` (raio mínimo)
const RELAX_ALFA := 0.5               # força do alisamento por iteração (0-1)
const RELAX_DILATACAO := 6            # pontos de cada lado da curva apertada que também são alisados
const RELAX_MAX_ITER := 400


## Fecha a curva se o último ponto não coincidir com o primeiro. Não altera a original.
static func fechar(curva: Curve2D) -> Curve2D:
	var n := curva.point_count
	if n < 2:
		return curva
	if curva.get_point_position(0).distance_to(curva.get_point_position(n - 1)) < 1.0:
		return curva
	var fechada := curva.duplicate() as Curve2D
	fechada.add_point(fechada.get_point_position(0))
	return fechada


## Cria uma curva fechada e suave (sem cantos nem overshoot) que passa por todos os
## pontos. Os handles apontam na direção média entre o troço que chega e o que sai e
## têm comprimento proporcional a cada troço, por isso a curva não faz «picos» quando
## os pontos estão desigualmente espaçados. O último ponto repete o primeiro.
static func curva_suave(pts: Array[Vector2]) -> Curve2D:
	var n := pts.size()
	var curva := Curve2D.new()
	for i in n + 1:
		var p := pts[i % n]
		var antes := p - pts[(i - 1 + n) % n]
		var depois := pts[(i + 1) % n] - p
		var t := antes.normalized() + depois.normalized()
		t = t.normalized() if t.length_squared() > 0.0001 else depois.normalized()
		curva.add_point(p, -t * antes.length() * TENSAO_SPLINE, t * depois.length() * TENSAO_SPLINE)
	return curva


## Se a curva é uma poligonal (nenhum ponto tem handles, como um Path2D desenhado só
## com cliques), devolve uma versão com os cantos arredondados: os troços ficam RETOS
## e só os cantos são suavizados (ver arredondar_cantos). Se já tem handles, devolve-a
## tal como está. Não altera a original.
static func suavizar_poligonal(curva: Curve2D) -> Curve2D:
	var n := curva.point_count
	if n < 3:
		return curva
	for i in n:
		if curva.get_point_in(i) != Vector2.ZERO or curva.get_point_out(i) != Vector2.ZERO:
			return curva
	var pts: Array[Vector2] = []
	for i in n:
		pts.append(curva.get_point_position(i))
	if pts[0].distance_to(pts[n - 1]) < 1.0:
		pts.remove_at(n - 1)
	if pts.size() < 3:
		return curva
	return arredondar_cantos(pts)


## Poligonal fechada com os cantos arredondados por curvas de Bézier quadráticas.
## Em cada vértice corta-se uma distância `corte` para trás e para a frente (no máximo
## FRACAO_CANTO do troço mais curto e CORTE_CANTO_MAX) e liga-se com uma curva cujo
## ponto de controlo é o próprio vértice. Entre cantos a pista é uma reta, por isso
## não há «barrigas» nas retas longas como acontecia com a spline que passa por todos
## os pontos (curva_suave). Vértices quase alinhados ficam como estão. O último ponto
## repete o primeiro.
static func arredondar_cantos(pts: Array[Vector2]) -> Curve2D:
	var n := pts.size()
	var curva := Curve2D.new()
	for i in n:
		var p := pts[i]
		var antes := p - pts[(i - 1 + n) % n]
		var depois := pts[(i + 1) % n] - p
		var comp_antes := antes.length()
		var comp_depois := depois.length()
		if comp_antes < 0.001 or comp_depois < 0.001:
			continue   # pontos repetidos
		var u1 := antes / comp_antes
		var u2 := depois / comp_depois
		if u1.dot(u2) > 0.9998:
			curva.add_point(p)   # praticamente em linha reta
			continue
		var corte := minf(minf(comp_antes, comp_depois) * FRACAO_CANTO, CORTE_CANTO_MAX)
		var a := p - u1 * corte
		var b := p + u2 * corte
		# Bézier quadrática (a, p, b) escrita como cúbica: handles a 2/3 do ponto de controlo
		curva.add_point(a, Vector2.ZERO, (p - a) * (2.0 / 3.0))
		curva.add_point(b, (p - b) * (2.0 / 3.0), Vector2.ZERO)
	if curva.point_count > 0:
		curva.add_point(curva.get_point_position(0))
	return curva


## Amostra a curva (fechada) em pontos IGUALMENTE espaçados ao longo do percurso: a
## linha central. O espaçamento é ajustado para dar um número inteiro de pontos, de
## modo a que a curva feche sem emenda. Usa a curva «cozida» com passo pequeno, o que
## evita as arestas e o espaçamento irregular do tessellate_even_length.
static func amostrar(curva: Curve2D) -> PackedVector2Array:
	var c := suavizar_poligonal(fechar(curva)).duplicate() as Curve2D
	c.bake_interval = INTERVALO_BAKE
	var comprimento := c.get_baked_length()
	var pontos := PackedVector2Array()
	if comprimento <= 0.0:
		return pontos
	var n := maxi(roundi(comprimento / ESPACAMENTO), 8)
	var passo := comprimento / n
	for i in n:
		pontos.append(c.sample_baked(i * passo, true))
	return pontos


## Calcula as bordas a partir da linha central. Em cada ponto o deslocamento é feito
## ao longo da média das normais dos dois segmentos vizinhos e corrigido (mitra) para
## a pista ter sempre a mesma largura, mesmo nas curvas.
## Devolve {"esquerda": PackedVector2Array, "direita": PackedVector2Array}
static func calcular_bordas(linha: PackedVector2Array, largura: float) -> Dictionary:
	var n := linha.size()
	var esquerda := PackedVector2Array()
	var direita := PackedVector2Array()
	esquerda.resize(n)
	direita.resize(n)
	for i in n:
		var d1 := (linha[i] - linha[(i - 1 + n) % n]).normalized()
		var d2 := (linha[(i + 1) % n] - linha[i]).normalized()
		var n1 := Vector2(-d1.y, d1.x)
		var n2 := Vector2(-d2.y, d2.x)
		var normal := n1 + n2
		normal = normal.normalized() if normal.length_squared() > 0.0001 else n2
		var mitra := 1.0 / maxf(normal.dot(n2), 0.5)
		var deslocamento := normal * (largura * 0.5 * mitra)
		esquerda[i] = linha[i] + deslocamento
		direita[i] = linha[i] - deslocamento
	return {"esquerda": esquerda, "direita": direita}


## Lista de problemas que a pista tem para esta largura (vazia = pista válida).
static func problemas(linha: PackedVector2Array, largura: float) -> PackedStringArray:
	var lista := PackedStringArray()
	var raio_necessario := largura * 0.5 + MARGEM_CURVA
	var raio := raio_minimo(linha)
	if raio <= raio_necessario:
		lista.append("curva demasiado apertada para a largura (raio mínimo %.0f px, precisa de mais de %.0f px)" % [raio, raio_necessario])
	var distancia_necessaria := largura + MARGEM_PROXIMIDADE
	var distancia := distancia_minima_entre_trocos(linha, largura)
	if distancia <= distancia_necessaria:
		lista.append("troços da pista demasiado próximos (%.0f px, precisa de mais de %.0f px)" % [distancia, distancia_necessaria])
	return lista


## Raio de curvatura mínimo ao longo da linha central: raio da circunferência que
## passa por três pontos (i - k, i, i + k). Reto = infinito.
static func raio_minimo(linha: PackedVector2Array) -> float:
	var n := linha.size()
	var min_r := INF
	for i in n:
		var a := linha[(i - PASSO_CURVATURA + n) % n]
		var b := linha[i]
		var c := linha[(i + PASSO_CURVATURA) % n]
		var dobro_area := absf((b - a).cross(c - a))
		if dobro_area > 0.0001:
			min_r = minf(min_r, a.distance_to(b) * b.distance_to(c) * a.distance_to(c) / (2.0 * dobro_area))
	return min_r


## Raio de curvatura em cada ponto da linha (circunferência por i-k, i, i+k). Reto = INF.
static func raios_curvatura(linha: PackedVector2Array) -> PackedFloat32Array:
	var n := linha.size()
	var raios := PackedFloat32Array()
	raios.resize(n)
	for i in n:
		var a := linha[(i - PASSO_CURVATURA + n) % n]
		var b := linha[i]
		var c := linha[(i + PASSO_CURVATURA) % n]
		var dobro_area := absf((b - a).cross(c - a))
		if dobro_area > 0.0001:
			raios[i] = a.distance_to(b) * b.distance_to(c) * a.distance_to(c) / (2.0 * dobro_area)
		else:
			raios[i] = INF
	return raios


## Alisa a linha central SÓ onde o raio de curvatura é menor que o necessário para a largura
## (metade da largura + MARGEM_CURVA). Nesses pontos a borda interior dobra-se sobre si própria
## (os «triângulos» e picos nas curvas apertadas) e as paredes de colisão cruzam-se.
## Uma linha que já cumpre o raio mínimo sai igual. Devolve sempre o mesmo nº de pontos,
## igualmente espaçados. A forma geral mantém-se (desvio típico de 20-50 px nas curvas corrigidas).
static func relaxar_curvatura(linha: PackedVector2Array, largura: float) -> PackedVector2Array:
	var n := linha.size()
	if n < 8:
		return linha
	var alvo := largura * 0.5 + MARGEM_CURVA + RELAX_MARGEM
	var atual := linha
	for _iteracao in RELAX_MAX_ITER:
		var raios := raios_curvatura(atual)
		var peso := PackedFloat32Array()
		peso.resize(n)
		var ha_problema := false
		for i in n:
			if raios[i] >= alvo:
				continue
			ha_problema = true
			for d in range(-RELAX_DILATACAO, RELAX_DILATACAO + 1):
				var j := (i + d + n) % n
				peso[j] = maxf(peso[j], 1.0 - absf(d) / float(RELAX_DILATACAO + 1))
		if not ha_problema:
			return atual
		var seguinte := PackedVector2Array()
		seguinte.resize(n)
		for i in n:
			var media := (atual[(i - 1 + n) % n] + atual[(i + 1) % n]) * 0.5
			seguinte[i] = atual[i] + (media - atual[i]) * (RELAX_ALFA * peso[i])
		atual = _reamostrar_fechada(seguinte)
	return atual


## Mesmos n pontos, mas igualmente espaçados ao longo da linha fechada.
static func _reamostrar_fechada(linha: PackedVector2Array) -> PackedVector2Array:
	var n := linha.size()
	var acumulado := PackedFloat64Array()
	acumulado.resize(n + 1)
	var total := 0.0
	for i in n:
		acumulado[i] = total
		total += linha[i].distance_to(linha[(i + 1) % n])
	acumulado[n] = total
	var passo := total / n
	var saida := PackedVector2Array()
	saida.resize(n)
	var seg := 0
	for k in n:
		var s := passo * k
		while seg < n - 1 and acumulado[seg + 1] < s:
			seg += 1
		var comp := acumulado[seg + 1] - acumulado[seg]
		var t := 0.0 if comp < 0.0001 else (s - acumulado[seg]) / comp
		saida[k] = linha[seg].lerp(linha[(seg + 1) % n], clampf(t, 0.0, 1.0))
	return saida


## Menor distância entre dois troços da pista que estão longe um do outro ao longo
## do percurso (evita bordas a sobrepor-se / pista a tocar nela própria).
static func distancia_minima_entre_trocos(linha: PackedVector2Array, largura: float) -> float:
	var amostra := PackedVector2Array()
	for i in range(0, linha.size(), AMOSTRA_PROXIMIDADE):
		amostra.append(linha[i])
	var m := amostra.size()
	var separacao_min := ceili(largura * 2.0 / (ESPACAMENTO * AMOSTRA_PROXIMIDADE)) + 8
	var min_d2 := INF
	for i in m:
		for j in range(i + 1, m):
			var sep := mini(j - i, m - (j - i))
			if sep <= separacao_min:
				continue
			min_d2 = minf(min_d2, amostra[i].distance_squared_to(amostra[j]))
	return sqrt(min_d2)