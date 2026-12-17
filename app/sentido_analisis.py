"""Si cada análisis nombrado entra o sale de la orden, por cómo está armada la frase (ERR-215).

Es la RED de la lectura del modelo, que manda (ver `cambios_analisis`): sirve para el turno en que
el modelo no dijo nada. Función pura sobre el texto normalizado de `lectura_catalogo`.
"""
import re

ENTRA, SALE, QUEDA = "entra", "sale", "queda"

_MARCAS = re.compile(
    # «no es un cambio», «no necesito ninguna corrección»: no ordena nada.
    r"(?P<nada>\bno (?:es|son|hay|pido|solicito|requier\w+|necesit\w+|quier\w+|hag\w*|hac\w+|realic\w+) (?:(?:un|una|ningun|ninguna|hacer|de|para) ){0,3}(?:cambi\w*|correcc\w*|modific\w*))|"
    r"(?P<queda>\b(?<!\bno )(?<!\bno debe )(?<!\bno deben )(?<!\bno se )(?:(?:orden|pedido|perfil|que|ya) (?:ya |tambien )?inclu(?:y[ea]n?|ian?)|(?:se |deben? |tienen? que )?(?:mant[ei]\w*|qued(?:a|an|e|en|ar|arse|aria|arian)|sigu(?:e|en)|conserv\w*)(?: (?:sin cambios?|igual(?:es)?|como esta\w*))?"
    r"|dej(?:a|e|o)\w*(?: (?:sin cambios?|igual(?:es)?|como esta\w*))?|(?:sin cambios?|igual(?:es)?)(?= (?:el|la|los|las)\b))\b)"
    r"|(?P<sale>\b(?:quit\w*|sac(?:a|ar|o|as|ame|ale|alo|ala|alos|alas|arle|arlo|arla|amos|uen|quen|que)|elimin\w*|retir(?!o\b)\w*|remov\w*|remuev\w*|suprim\w*|descart\w*|cancel\w*|borr(?!elia)\w*"
    r"|exclu\w*|sin (?:inclu|agreg|carg|pon)\w*|no (?:deben? |tienen? que |se )?(?:qued|dej)\w*|sin(?! (?:observ|ningun|nada|mas|cambi))|menos|excepto|salvo|ya no(?: \w+)?"
    r"|no (?:l[oa]s? |les? |me |se )?(?:quer|quier|va|hag|pid|incluy|necesit|pong|hace falta)\w*"
    r"(?! (?:correg|cambi|modific|ningun|nada|hacer|solicit)))\b)"
    r"|(?P<cambia>\b(?:(?<!ningun )(?<!sin )(?<!otro )(?<!algun )cambi\w*|re?emplaz\w*|sustitu\w*|en (?:vez|lugar|cambio) del?)\b)"
    r"|(?P<entra>\b(?:agreg\w*|adicion(?!al)\w*|sum(?:a|ar|ale|ame|en|emos|o)|pon\w*|anad\w*|inclu(?!id)\w*|incorpor\w*|carg\w*|registr(?!aron|ad)\w*|hag\w*|realiz\w*|met(?:e|er|ele|eme)"
    r"|(?<!no )(?:quiero|queremos|quisiera|quisieramos|necesito|necesitamos)|mejor)\b)"
    r"|(?P<solo>\b(?:solo|solamente|unicamente)\b)"
    r"|(?P<por>\b(?:por(?! fa)|con)\b)")
_ATRAS = re.compile(r"^(?:ya )?no\b|^\w+(?:lo|la|los|las)$")  # «el 1101 ya no», «ese quítalo»
_CON_LO = re.compile(r"^\w+(?:lo|la|los|las)$")  # «Quedó el cortisol por error. Quítenlo»
_NO_PEGADO = re.compile(r"\b(?:no|ni) (?:(?:es|era|son|eran|el|la|los|las|un|una|lo|le|me|de) )*$")
_SOLO = re.compile(r"\b(?:solo|solamente|unicamente|nada mas|no mas)\b(?!,? sino\b)"
                   r"(?! (?:(?:quer|quier|quisier|necesit)\w* )?(?:saber|consult|pregunt|confirm|averigu|es |era |por |para ))")
# «Quita todos menos el 1101», «deja el 1101 y quita lo demás».
_MENOS_ESTOS = re.compile(r"\b(?:quit|sac|elimin|borr)\w* (?:\w+ ){0,3}?(?:menos|excepto|salvo)\b"
                          r"|\b(?:quit|sac|elimin|borr)\w* (?:todo )?(?:lo demas|los demas|las demas|el resto|lo otro|los otros)\b"
                          r"(?!(?: analisis| examenes| pruebas| estudios)?\s*[:(])")  # «elimina los demás: 1507, 1105» los nombra
_SOLO_CAMBIA = re.compile(r"\b(?:solo|solamente|unicamente) (?:me |le |te )?(?:falta\w*|agreg\w*|sum\w*|anad\w*|quit\w*|sac\w*|retir\w*|elimin\w*|cambi\w*)"
                          r"|\b(?:agreg\w*|sum\w*|anad\w*|quit\w*|sac\w*|retir\w*|elimin\w*) (?:solo|solamente|unicamente)\b")
_REEMPLAZO = re.compile(r"\b(?:cambi\w*|re?emplaz\w*|sustitu\w*)\b[^.\n]*?\bpor\b|\bmejor\b(?! (?:dicho|agreg|sum|anad|pon|adicion))")
_TODO = re.compile(r"\b(?:los|las|todos?|todas?|esos|esas) (?:los |las )?(?:analisis|examenes|pruebas|estudios)\b|\btodo\b")


# «Quiten el 1301. Perdón, corrijo: el 1302»: lo de antes vale solo si el modelo también lo leyó.
_SE_CORRIGE = re.compile(r"\b(?:perdon\w*|disculp\w*|corrijo|me equivoque|digo|no mentira)\b")
_SE_DICE_DESPUES = re.compile(r"\b(?:qued|sigu)|^(?:se|deben?|tienen?) |igual|sin cambio|como esta|l[oa]s?$")
_SUMA = re.compile(r"\b(?:agreg|adicion(?!al)|sum[aeo]|anad|incorpor)")
_DEJA = re.compile(r"\b(?:dej|qued|manten|manteng|conserv|quier|quer|neces)\w*(?: \w+){0,3} $")
_LO_DEMAS = re.compile(r"\b(?:demas|resto|otr[oa]s?)\b")


def solo_estos(texto: str) -> bool:
    """«Solo el 1101», «déjame nada más el hemograma»: lo demás sale."""
    if saca_el_resto(texto):
        return True
    if _SOLO_CAMBIA.search(texto):
        return False
    # «Agreguen ALT y colesterol. Perdón, solo colesterol»: ese «solo» es de lo que agrega, no de la orden.
    return any(not _SUMA.search(texto[:m.start()]) or _DEJA.search(texto[:m.start()]) for m in _SOLO.finditer(texto))


def saca_el_resto(texto: str) -> bool:
    return bool(_MENOS_ESTOS.search(texto))


def reemplaza(texto: str) -> bool:
    """«Cambia el perfil por el 155», «mejor el 155»: entra uno y sale lo que ocupaba su lugar."""
    return bool(_REEMPLAZO.search(texto))


def habla_de_todo(texto: str) -> bool:
    return bool(_TODO.search(texto))


def sin_verbos(texto: str) -> str:
    """El texto con los verbos tapados con comas, sin correr de lugar lo demás."""
    return _MARCAS.sub(lambda m: m[0] if m.lastgroup == "por" else "," * len(m[0]), texto)


def donde_se_corrige(texto: str) -> int:
    """Dónde empieza la corrección («perdón, corrijo: …»), o 0 si no se corrige."""
    return max((m.start() for m in _SE_CORRIGE.finditer(texto)), default=0)


def hay_orden_de_cambio(texto: str) -> bool:
    """«Agrega», «quita», «cambia»: no alcanza con «necesito» ni con «la orden incluye»."""
    return any(m.lastgroup in ("sale", "cambia") or re.match(r"agreg|adicion|sum|anad|pon", m[0])
               for m in _MARCAS.finditer(texto))


def cambia_uno_por_otro(texto: str) -> bool:
    return any(m.lastgroup == "cambia" for m in _MARCAS.finditer(texto))


def hay_verbo(texto: str) -> bool:
    return any(m.lastgroup not in ("por", "nada") for m in _MARCAS.finditer(texto))


def pide_quitar(texto: str) -> bool:
    return any(m.lastgroup in ("sale", "cambia") for m in _MARCAS.finditer(texto))


def no_elige(mensaje: str) -> bool:
    """Con una lista en pantalla, «quiten el cortisol (1505)» no está eligiendo el 1505."""
    texto = mensaje.lower()
    return pide_quitar(texto) or (len(texto.split()) > 8 and hay_orden_de_cambio(texto))


def sentidos(texto: str, lugares: list[int], en_la_orden: set[int]) -> dict[int, str | None]:
    """{lugar: ENTRA | SALE | None}. None: la frase no lo dice («1101 y sodio»)."""
    pasos = sorted([(m.start(), 0, m) for m in _MARCAS.finditer(texto)] + [(p, 1, None) for p in set(lugares)],
                   key=lambda p: p[:2])
    pasos += [(m.start(), 2, None) for m in re.finditer(r"[.!](?=\s)|\?(?=\s)(?!\s*\n)", texto)]  # la orden dada termina con la frase
    pasos.sort(key=lambda p: p[:2])
    salida, modo, salio, previos, desde_el_verbo, verbo, cerrado = {}, None, False, [], [], 0, False
    otra_frase, ultimo_verbo = False, ""
    for i, (lugar, es_mencion, marca) in enumerate(pasos):
        if es_mencion == 2:
            modo, cerrado, desde_el_verbo, otra_frase = None, True, [], True
            continue
        if not es_mencion:
            tipo = marca.lastgroup
            if tipo == "nada":
                continue
            if tipo == "solo":  # «quitando únicamente el BUN» sigue siendo quitar
                modo, cerrado = (modo if modo and len(texto[verbo:marca.start()].split()) <= 1 else ENTRA), True
                continue
            sigue = pasos[i + 1] if i + 1 < len(pasos) else None
            pegada = sigue and sigue[1] == 1 and len(texto[marca.end():sigue[0]].split()) <= 1  # «ya no el 1101»
            if tipo in ("sale", "cambia") and previos and not pegada and (_CON_LO if otra_frase else _ATRAS).search(marca[0]):
                plural = marca[0].endswith(("los", "las", "n")) or marca[0].startswith("ya no")
                for p in previos if plural else previos[-1:]:
                    salida[p] = SALE
                salio = True
            if tipo == "queda" and desde_el_verbo and _cierra(texto, desde_el_verbo[-1], marca, sigue):
                # «quítenle el BUN; el hemograma y la ALT quedan igual»: se lo dice de los de atrás.
                suyos = [p for p in desde_el_verbo if not re.search(r"[;:\n]", texto[p:desde_el_verbo[-1]])]
                if modo and suyos == desde_el_verbo:
                    # el primero es el que se quita, aunque lo nombre con el código al lado
                    suyos = [p for p in suyos if re.search(r",| y | e ", texto[suyos[0]:p])]
                salida.update(dict.fromkeys(suyos, QUEDA))
            if tipo == "por":
                # «1301 por 1507»: el de antes sale si está en la orden.
                if modo in (SALE, "cambia") or (marca[0] == "por" and modo is None and not otra_frase and previos and previos[-1] in en_la_orden):
                    if modo is None:
                        salida[previos[-1]] = SALE
                    modo = QUEDA if marca[0] == "con" and ultimo_verbo == "sin" else ENTRA  # «sin glucosa, con hemograma»
            else:
                modo = {"sale": SALE, "entra": ENTRA, "queda": QUEDA}.get(tipo, "cambia")
                salio, ultimo_verbo = False if tipo == "cambia" else salio, marca[0]
            cerrado, desde_el_verbo, verbo = True, [], marca.end()
            continue
        desde_el_verbo.append(lugar)
        if cerrado:  # «debe quedar el 1101; no, mejor quítenlo»: habla del último nombrado
            previos, cerrado, otra_frase = [], False, False
        if _NO_PEGADO.search(texto[:lugar]):
            salida[lugar] = SALE
        elif modo == "cambia":
            # «en vez de 1301 potasio»: el que no estaba en la orden es el que entra.
            salida[lugar] = ENTRA if salio and lugar not in en_la_orden else SALE
            salio = True
        else:
            salida[lugar] = modo
            if modo != SALE:
                previos.append(lugar)
    return salida


def _cierra(texto: str, ultimo: int, marca: re.Match, sigue: tuple | None) -> bool:
    """«El 1101 y el 1303 quedan igual»: el verbo habla de lo que vino antes y no de lo que sigue."""
    if sigue and sigue[2] and sigue[2].lastgroup == "solo":
        return False  # «estaban el 1105 y el 1302; que quede solamente el 1404»
    medio = texto[ultimo:marca.start()]
    if not _SE_DICE_DESPUES.search(marca[0]) or re.search(r"[;\n]", medio) or _LO_DEMAS.search(medio) or len(medio.split()) > 10:
        return False
    return not (sigue and sigue[1] == 1) or bool(re.search(r"[.,;\n]", texto[marca.end():sigue[0]]))
