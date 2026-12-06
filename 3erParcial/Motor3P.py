import os
import re
import json
import threading
import unicodedata
from typing import List, Dict, Tuple, Optional, Set


# ==============================================================================
# 0. GESTOR DE ESCENARIOS CON NOMBRE Y PERSISTENCIA EN DISCO (JSON)
# ==============================================================================
try:
    DIRECTORIO_BASE = os.path.dirname(os.path.abspath(__file__))
except NameError:
    DIRECTORIO_BASE = os.getcwd()

ARCHIVO_ESCENARIOS = os.path.join(DIRECTORIO_BASE, "escenarios_3er_parcial.json")

ESCENARIOS_PREDETERMINADOS: Dict[str, List[str]] = {
    "Caso del Video (2 cerradas, 1 abierta)": [
        "Si es de día, entonces voy a trabajar",
        "Si llueve, entonces no voy a trabajar",
        "Es de día",
    ],
    "Cadena de Deducción (Trabajo y Salida)": [
        "Si es de día, entonces voy a trabajar",
        "Si voy a trabajar y no llueve, entonces salgo temprano",
        "Es de día",
        "No llueve",
    ],
    "Caso Inconsistente (Todas cerradas)": [
        "Si es de día, entonces voy a trabajar",
        "Si llueve, entonces no voy a trabajar",
        "Es de día y llueve",
    ],
}


class GestorEscenarios:
    """Guarda y carga escenarios por nombre y recuerda el último escenario abierto."""

    @staticmethod
    def _cargar_archivo() -> dict:
        if os.path.exists(ARCHIVO_ESCENARIOS):
            try:
                with open(ARCHIVO_ESCENARIOS, "r", encoding="utf-8") as f:
                    datos = json.load(f)
                if isinstance(datos, dict) and "escenarios" in datos:
                    return datos
            except (OSError, json.JSONDecodeError):
                pass

        nombre_inicial = "Caso del Video (2 cerradas, 1 abierta)"
        datos_iniciales = {
            "ultimo_nombre": nombre_inicial,
            "ultimas_reglas": list(ESCENARIOS_PREDETERMINADOS[nombre_inicial]),
            "escenarios": dict(ESCENARIOS_PREDETERMINADOS),
        }
        GestorEscenarios._guardar_archivo(datos_iniciales)
        return datos_iniciales

    @staticmethod
    def _guardar_archivo(datos: dict) -> None:
        try:
            with open(ARCHIVO_ESCENARIOS, "w", encoding="utf-8") as f:
                json.dump(datos, f, ensure_ascii=False, indent=2)
        except OSError as e:
            print(f"  [Aviso] No se pudo guardar en disco: {e}")

    @classmethod
    def obtener_ultimo_escenario(cls) -> Tuple[str, List[str]]:
        datos = cls._cargar_archivo()
        nombre = datos.get("ultimo_nombre", "Escenario actual")
        reglas = datos.get("ultimas_reglas", [])
        if not reglas:
            nombre = "Caso del Video (2 cerradas, 1 abierta)"
            reglas = list(ESCENARIOS_PREDETERMINADOS[nombre])
        return nombre, reglas

    @classmethod
    def registrar_ultimo_visto(cls, nombre: str, reglas: List[str]) -> None:
        datos = cls._cargar_archivo()
        datos["ultimo_nombre"] = nombre
        datos["ultimas_reglas"] = list(reglas)
        cls._guardar_archivo(datos)

    @classmethod
    def guardar_escenario_con_nombre(cls, nombre: str, reglas: List[str]) -> None:
        nombre_limpio = nombre.strip()
        if not nombre_limpio:
            return
        datos = cls._cargar_archivo()
        datos["escenarios"][nombre_limpio] = list(reglas)
        datos["ultimo_nombre"] = nombre_limpio
        datos["ultimas_reglas"] = list(reglas)
        cls._guardar_archivo(datos)

    @classmethod
    def listar_escenarios(cls) -> List[Tuple[str, List[str]]]:
        datos = cls._cargar_archivo()
        return list(datos.get("escenarios", {}).items())

    @classmethod
    def cargar_escenario_por_nombre(cls, nombre: str) -> Optional[List[str]]:
        datos = cls._cargar_archivo()
        escenarios = datos.get("escenarios", {})
        if nombre in escenarios:
            reglas = list(escenarios[nombre])
            datos["ultimo_nombre"] = nombre
            datos["ultimas_reglas"] = reglas
            cls._guardar_archivo(datos)
            return reglas
        return None

    @classmethod
    def eliminar_escenario(cls, nombre: str) -> bool:
        datos = cls._cargar_archivo()
        escenarios = datos.get("escenarios", {})
        if nombre in escenarios:
            del escenarios[nombre]
            cls._guardar_archivo(datos)
            return True
        return False


# ==============================================================================
# 1. ÁRBOL DE SINTAXIS ABSTRACTA (AST) PARA FÓRMULAS LÓGICAS
# ==============================================================================
class Formula:
    """Clase base para todas las fórmulas bien formadas (FBF)."""
    def es_literal(self) -> bool:
        return False


class Atomo(Formula):
    def __init__(self, letra: str):
        self.letra = letra

    def es_literal(self) -> bool:
        return True

    def __str__(self) -> str:
        return self.letra

    def __repr__(self) -> str:
        return self.letra

    def __eq__(self, other) -> bool:
        return isinstance(other, Atomo) and self.letra == other.letra

    def __hash__(self) -> int:
        return hash(("ATOMO", self.letra))


class Negacion(Formula):
    def __init__(self, operando: Formula):
        self.operando = operando

    def es_literal(self) -> bool:
        return isinstance(self.operando, Atomo)

    def __str__(self) -> str:
        if isinstance(self.operando, (Atomo, Negacion)):
            return f"¬{self.operando}"
        return f"¬({self.operando})"

    def __repr__(self) -> str:
        return str(self)

    def __eq__(self, other) -> bool:
        return isinstance(other, Negacion) and self.operando == other.operando

    def __hash__(self) -> int:
        return hash(("¬", self.operando))


class Binaria(Formula):
    def __init__(self, op: str, izq: Formula, der: Formula):
        self.op = op
        self.izq = izq
        self.der = der

    def es_literal(self) -> bool:
        return False

    def __str__(self) -> str:
        izq_str = f"({self.izq})" if isinstance(self.izq, Binaria) else str(self.izq)
        der_str = f"({self.der})" if isinstance(self.der, Binaria) else str(self.der)
        return f"{izq_str} {self.op} {der_str}"

    def __repr__(self) -> str:
        return str(self)

    def __eq__(self, other) -> bool:
        return (
            isinstance(other, Binaria)
            and self.op == other.op
            and self.izq == other.izq
            and self.der == other.der
        )

    def __hash__(self) -> int:
        return hash((self.op, self.izq, self.der))


# ==============================================================================
# 2. ANALIZADOR DE LENGUAJE NATURAL (ESPAÑOL) A LÓGICA PROPOSICIONAL
# ==============================================================================
class AnalizadorLenguajeNatural:
    """
    Convierte reglas en español a fórmulas bien formadas (FBF),
    reutilizando átomos idénticos (insensible a acentos) y detectando negaciones y los 5 conectivos.
    """
    PREFIJOS_NEGACION_COMPUESTA = (
        "no es cierto que ",
        "no ocurre que ",
        "es falso que ",
        "no se cumple que ",
        "no pasa que ",
    )

    def __init__(self):
        self.clave_a_letra: Dict[str, str] = {}
        self.significado_a_letra: Dict[str, str] = {}
        self.letra_a_significado: Dict[str, str] = {}
        self.pool_letras = [chr(c) for c in range(ord("p"), ord("z") + 1)] + [
            chr(c) for c in range(ord("a"), ord("o") + 1)
        ]
        self.indice_letra = 0

    @staticmethod
    def _limpiar_texto(texto: str) -> str:
        t = texto.strip().lower()
        t = re.sub(r"^[«»\"'¡!¿?\.,;:\s]+|[«»\"'¡!¿?\.,;:\s]+$", "", t)
        t = re.sub(r"\s+", " ", t)
        return t

    @staticmethod
    def _clave_normalizada(texto: str) -> str:
        """Elimina tildes para emparejar frases dictadas por voz con las escritas."""
        nfd = unicodedata.normalize("NFD", texto)
        sin_tildes = "".join(c for c in nfd if unicodedata.category(c) != "Mn")
        return sin_tildes

    @staticmethod
    def _tiene_parentesis_externos(texto: str) -> bool:
        if not (texto.startswith("(") and texto.endswith(")")):
            return False
        profundidad = 0
        for i, ch in enumerate(texto):
            if ch == "(":
                profundidad += 1
            elif ch == ")":
                profundidad -= 1
                if profundidad == 0 and i < len(texto) - 1:
                    return False
        return profundidad == 0

    @staticmethod
    def _dividir_nivel_cero(texto: str, patron: str) -> Optional[Tuple[str, str]]:
        """Divide el texto por una expresión regular solo si está fuera de paréntesis."""
        for match in re.finditer(patron, texto):
            inicio = match.start()
            profundidad = texto[:inicio].count("(") - texto[:inicio].count(")")
            if profundidad == 0:
                izq = texto[: match.start()].strip()
                der = texto[match.end() :].strip()
                if izq and der:
                    return izq, der
        return None

    def _obtener_o_crear_atomo(self, frase: str, permitir_crear: bool = True) -> Optional[Atomo]:
        frase_limpia = self._limpiar_texto(frase)
        clave = self._clave_normalizada(frase_limpia)

        if clave in self.clave_a_letra:
            return Atomo(self.clave_a_letra[clave])

        if not permitir_crear:
            return None

        if self.indice_letra < len(self.pool_letras):
            letra = self.pool_letras[self.indice_letra]
        else:
            letra = f"p{self.indice_letra}"
        self.indice_letra += 1
        self.clave_a_letra[clave] = letra
        self.significado_a_letra[frase_limpia] = letra
        self.letra_a_significado[letra] = frase_limpia
        return Atomo(letra)

    def parsear(self, oracion: str) -> Formula:
        s = self._limpiar_texto(oracion)

        while self._tiene_parentesis_externos(s):
            s = self._limpiar_texto(s[1:-1])

        # 1. Negación explícita de una oración compuesta: "no es cierto que ...", "no (...)"
        for prefijo in self.PREFIJOS_NEGACION_COMPUESTA:
            if s.startswith(prefijo):
                return Negacion(self.parsear(s[len(prefijo) :]))

        if s.startswith("no (") and self._tiene_parentesis_externos(s[3:].strip()):
            return Negacion(self.parsear(s[3:].strip()[1:-1]))

        # 2. Bicondicional: "... si y solo si ..."
        div_iff = self._dividir_nivel_cero(s, r",?\s+si\s+y\s+s[oó]lo\s+si\s+")
        if div_iff:
            izq, der = div_iff
            return Binaria("↔", self.parsear(izq), self.parsear(der))

        # 3. Condicional: "si ... entonces ..." (acepta "si" o "sí" por dictado de voz)
        m_si = re.match(r"^s[ií]\s+(.+)$", s)
        if m_si:
            cuerpo = m_si.group(1).strip()
            div_imp = self._dividir_nivel_cero(cuerpo, r"(?:,\s*|\s+)entonces\s+")
            if div_imp:
                antecedente, consecuente = div_imp
                return Binaria("→", self.parsear(antecedente), self.parsear(consecuente))

        # 4. Disyunción: "... o ..."
        div_or = self._dividir_nivel_cero(s, r",?\s+o\s+")
        if div_or:
            izq, der = div_or
            return Binaria("∨", self.parsear(izq), self.parsear(der))

        # 5. Conjunción: "... y ..."
        div_and = self._dividir_nivel_cero(s, r",?\s+y\s+")
        if div_and:
            izq, der = div_and
            return Binaria("∧", self.parsear(izq), self.parsear(der))

        # 6. Negación al inicio de proposición ("no voy a trabajar", "no no llueve")
        if s == "no" or s.startswith("no "):
            resto = s[3:].strip()
            if resto:
                return Negacion(self.parsear(resto))

        # 7. Negación interna antes del verbo ("el tren no llega" -> ¬("el tren llega"))
        if " no " in s:
            partes = s.split(" no ", 1)
            forma_afirmativa = f"{partes[0].strip()} {partes[1].strip()}"
            atomo = self._obtener_o_crear_atomo(forma_afirmativa, permitir_crear=True)
            assert atomo is not None
            return Negacion(atomo)

        # 8. Proposición simple (átomo positivo)
        atomo = self._obtener_o_crear_atomo(s, permitir_crear=True)
        assert atomo is not None
        return atomo

    def consultar_meta(self, meta_texto: str) -> Tuple[Optional[Formula], str]:
        """
        Traduce una pregunta/meta (ej. '¿voy a trabajar?') sin crear átomos basura
        si la proposición no existe en la base de conocimiento.
        """
        limpia = self._limpiar_texto(meta_texto)
        limpia = re.sub(
            r"^(?:acaso\s+|ser[aá]\s+cierto\s+que\s+|es\s+cierto\s+que\s+|se\s+cumple\s+que\s+)",
            "",
            limpia,
        ).strip()

        if not limpia:
            return None, ""

        es_negada = False
        base = limpia
        if base.startswith("no "):
            es_negada = True
            base = base[3:].strip()
        elif " no " in base:
            es_negada = True
            partes = base.split(" no ", 1)
            base = f"{partes[0].strip()} {partes[1].strip()}"

        atomo = self._obtener_o_crear_atomo(base, permitir_crear=False)
        if atomo is None:
            return None, limpia
        return (Negacion(atomo) if es_negada else atomo), limpia

    def describir_formula_es(self, f: Formula) -> str:
        if isinstance(f, Atomo):
            return f"«{self.letra_a_significado.get(f.letra, f.letra)}»"
        if isinstance(f, Negacion) and isinstance(f.operando, Atomo):
            return f"«no {self.letra_a_significado.get(f.operando.letra, f.operando.letra)}»"
        return str(f)


# ==============================================================================
# 3. ESTRUCTURA DEL ÁRBOL SEMÁNTICO (TABLEAUX ANALÍTICOS — 2DO PARCIAL)
# ==============================================================================
class ItemFormula:
    """Representa una fórmula dentro de un nodo del árbol y si ya fue aplicada."""
    def __init__(self, id_linea: int, formula: Formula, origen: str):
        self.id_linea = id_linea
        self.formula = formula
        self.origen = origen
        self.aplicada: bool = False
        self.paso_aplicacion: Optional[int] = None

    def texto_mostrar(self) -> str:
        marca = f" ✓[{self.paso_aplicacion}]" if self.aplicada else ""
        return f"({self.id_linea}) {self.formula}{marca}"


class NodoTableau:
    """Nodo jerárquico del árbol semántico."""
    def __init__(self, items: List[ItemFormula], padre: Optional["NodoTableau"] = None):
        self.items: List[ItemFormula] = items
        self.padre: Optional["NodoTableau"] = padre
        self.hijos: List["NodoTableau"] = []
        self.cerrada: bool = False
        self.atomo_contradiccion: Optional[str] = None

    def es_hoja(self) -> bool:
        return len(self.hijos) == 0

    def obtener_camino_items(self) -> List[ItemFormula]:
        nodos = []
        actual: Optional[NodoTableau] = self
        while actual is not None:
            nodos.append(actual)
            actual = actual.padre
        nodos.reverse()
        camino = []
        for n in nodos:
            camino.extend(n.items)
        return camino

    def verificar_cierre(self) -> bool:
        positivos: Set[str] = set()
        negativos: Set[str] = set()

        for item in self.obtener_camino_items():
            f = item.formula
            if isinstance(f, Atomo):
                positivos.add(f.letra)
            elif isinstance(f, Negacion) and isinstance(f.operando, Atomo):
                negativos.add(f.operando.letra)

        contradicciones = sorted(positivos.intersection(negativos))
        if contradicciones:
            self.cerrada = True
            self.atomo_contradiccion = contradicciones[0]
            return True
        return False

    def obtener_hojas_abiertas_debajo(self) -> List["NodoTableau"]:
        if self.es_hoja():
            return [] if self.cerrada else [self]
        hojas = []
        for h in self.hijos:
            hojas.extend(h.obtener_hojas_abiertas_debajo())
        return hojas

    def obtener_todas_las_hojas(self) -> List["NodoTableau"]:
        if self.es_hoja():
            return [self]
        hojas = []
        for h in self.hijos:
            hojas.extend(h.obtener_todas_las_hojas())
        return hojas

    def obtener_modelo(self) -> Dict[str, str]:
        modelo: Dict[str, str] = {}
        for item in self.obtener_camino_items():
            f = item.formula
            if isinstance(f, Atomo):
                modelo[f.letra] = "V"
            elif isinstance(f, Negacion) and isinstance(f.operando, Atomo):
                modelo[f.operando.letra] = "F"
        return modelo


class MotorTableau:
    """
    Construye y desarrolla el árbol semántico aplicando las 9 reglas de expansión:
    - Reglas α (lineales, no bifurcan): ∧, ¬∨, ¬→, ¬¬
    - Reglas β (bifurcan en 2 ramas)  : ∨, →, ↔, ¬∧, ¬↔
    """
    def __init__(self, formulas_iniciales: List[Formula]):
        self.contador_lineas = 1
        self.paso_actual = 0
        self.bitacora_pasos: List[str] = []

        items_raiz = []
        for idx, f in enumerate(formulas_iniciales, 1):
            items_raiz.append(ItemFormula(self.contador_lineas, f, f"Regla R{idx}"))
            self.contador_lineas += 1

        self.raiz = NodoTableau(items_raiz)
        self.raiz.verificar_cierre()

    @staticmethod
    def clasificar_formula(f: Formula) -> Optional[Tuple[str, str, List[List[Formula]]]]:
        if f.es_literal():
            return None

        if isinstance(f, Negacion) and isinstance(f.operando, Negacion):
            return ("α", "Doble negación (¬¬)", [[f.operando.operando]])

        if isinstance(f, Binaria) and f.op == "∧":
            return ("α", "Conjunción (∧)", [[f.izq, f.der]])

        if isinstance(f, Negacion) and isinstance(f.operando, Binaria) and f.operando.op == "∨":
            return ("α", "Negación de disyunción (¬∨)", [[Negacion(f.operando.izq), Negacion(f.operando.der)]])

        if isinstance(f, Negacion) and isinstance(f.operando, Binaria) and f.operando.op == "→":
            return ("α", "Negación de condicional (¬→)", [[f.operando.izq, Negacion(f.operando.der)]])

        if isinstance(f, Binaria) and f.op == "∨":
            return ("β", "Disyunción (∨)", [[f.izq], [f.der]])

        if isinstance(f, Binaria) and f.op == "→":
            return ("β", "Condicional (→)", [[Negacion(f.izq)], [f.der]])

        if isinstance(f, Binaria) and f.op == "↔":
            return (
                "β",
                "Bicondicional (↔)",
                [[f.izq, f.der], [Negacion(f.izq), Negacion(f.der)]],
            )

        if isinstance(f, Negacion) and isinstance(f.operando, Binaria) and f.operando.op == "∧":
            return ("β", "Negación de conjunción (¬∧)", [[Negacion(f.operando.izq)], [Negacion(f.operando.der)]])

        if isinstance(f, Negacion) and isinstance(f.operando, Binaria) and f.operando.op == "↔":
            return (
                "β",
                "Negación de bicondicional (¬↔)",
                [[f.operando.izq, Negacion(f.operando.der)], [Negacion(f.operando.izq), f.operando.der]],
            )

        return None

    def _buscar_siguiente_formula_a_expandir(self) -> Optional[Tuple[NodoTableau, ItemFormula]]:
        candidatos_alfa: List[Tuple[NodoTableau, ItemFormula]] = []
        candidatos_beta: List[Tuple[NodoTableau, ItemFormula]] = []

        cola = [self.raiz]
        while cola:
            nodo = cola.pop(0)
            hojas_abiertas = nodo.obtener_hojas_abiertas_debajo()
            if hojas_abiertas:
                for item in nodo.items:
                    if not item.aplicada and not item.formula.es_literal():
                        info = self.clasificar_formula(item.formula)
                        if info:
                            if info[0] == "α":
                                candidatos_alfa.append((nodo, item))
                            else:
                                candidatos_beta.append((nodo, item))
            for h in nodo.hijos:
                cola.append(h)

        if candidatos_alfa:
            return candidatos_alfa[0]
        if candidatos_beta:
            return candidatos_beta[0]
        return None

    def construir(self):
        while True:
            seleccion = self._buscar_siguiente_formula_a_expandir()
            if seleccion is None:
                break

            nodo_origen, item = seleccion
            info = self.clasificar_formula(item.formula)
            if info is None:
                break

            tipo_regla, nombre_regla, ramas_formulas = info
            hojas_abiertas = nodo_origen.obtener_hojas_abiertas_debajo()

            if not hojas_abiertas:
                item.aplicada = True
                continue

            self.paso_actual += 1
            item.aplicada = True
            item.paso_aplicacion = self.paso_actual

            desc_ramas = " | ".join([", ".join(str(f) for f in r) for r in ramas_formulas])
            self.bitacora_pasos.append(
                f"Paso {self.paso_actual}: Aplicada [{nombre_regla}] sobre ({item.id_linea}) {item.formula} "
                f"==> genera [{desc_ramas}] en {len(hojas_abiertas)} rama(s) abierta(s) debajo."
            )

            for hoja in hojas_abiertas:
                for sub_formulas in ramas_formulas:
                    nuevos_items = []
                    for sf in sub_formulas:
                        nuevos_items.append(
                            ItemFormula(
                                self.contador_lineas,
                                sf,
                                f"De ({item.id_linea}) por {nombre_regla}",
                            )
                        )
                        self.contador_lineas += 1
                    nuevo_hijo = NodoTableau(nuevos_items, padre=hoja)
                    nuevo_hijo.verificar_cierre()
                    hoja.hijos.append(nuevo_hijo)


# ==============================================================================
# 4. MOTOR DE INFERENCIA: ENCADENAMIENTO ADELANTE Y ATRÁS (3ER PARCIAL)
# ==============================================================================
class ReglaProduccion:
    def __init__(self, codigo: str, texto_original: str, formula: Formula, premisas: List[Formula], conclusiones: List[Formula]):
        self.codigo = codigo
        self.texto_original = texto_original
        self.formula = formula
        self.premisas = premisas
        self.conclusiones = conclusiones


class MotorInferencia:
    """
    Ejecuta encadenamiento hacia adelante y hacia atrás correctamente separados:
    - Hechos iniciales: literales sueltos o extraídos de conjunciones (ej. 'Es de día y no llueve').
    - Reglas: condicionales (A → B) y bicondicionales (A ↔ B convertida en A → B y B → A).
    """

    def __init__(self, reglas_texto: List[str], analizador: Optional[AnalizadorLenguajeNatural] = None):
        self.analizador = analizador if analizador is not None else AnalizadorLenguajeNatural()
        self.formulas_todas: List[Tuple[str, str, Formula]] = []
        self.reglas: List[ReglaProduccion] = []
        self.hechos_iniciales_literales: List[Tuple[str, Formula]] = []

        for idx, texto in enumerate(reglas_texto, 1):
            codigo = f"R{idx}"
            form = self.analizador.parsear(texto)
            self.formulas_todas.append((codigo, texto, form))

            if isinstance(form, Binaria) and form.op == "→":
                premisas = self._descomponer_conjuncion(form.izq)
                conclusiones = self._descomponer_conjuncion(form.der)
                self.reglas.append(ReglaProduccion(codigo, texto, form, premisas, conclusiones))
            elif isinstance(form, Binaria) and form.op == "↔":
                p1 = self._descomponer_conjuncion(form.izq)
                p2 = self._descomponer_conjuncion(form.der)
                self.reglas.append(ReglaProduccion(f"{codigo}(→)", texto, Binaria("→", form.izq, form.der), p1, p2))
                self.reglas.append(ReglaProduccion(f"{codigo}(←)", texto, Binaria("→", form.der, form.izq), p2, p1))
            else:
                for lit in self._descomponer_conjuncion(form):
                    if lit.es_literal():
                        self.hechos_iniciales_literales.append((codigo, lit))

    @classmethod
    def _simplificar_doble_negacion(cls, form: Formula) -> Formula:
        while isinstance(form, Negacion) and isinstance(form.operando, Negacion):
            form = form.operando.operando
        return form

    @classmethod
    def _descomponer_conjuncion(cls, form: Formula) -> List[Formula]:
        form = cls._simplificar_doble_negacion(form)
        if isinstance(form, Binaria) and form.op == "∧":
            return cls._descomponer_conjuncion(form.izq) + cls._descomponer_conjuncion(form.der)
        if isinstance(form, Negacion) and isinstance(form.operando, Binaria) and form.operando.op == "∨":
            return cls._descomponer_conjuncion(Negacion(form.operando.izq)) + cls._descomponer_conjuncion(Negacion(form.operando.der))
        return [form]

    @staticmethod
    def _se_cumple_literal(lit: Formula, hechos: Dict[str, bool]) -> Optional[bool]:
        lit = MotorInferencia._simplificar_doble_negacion(lit)
        if isinstance(lit, Atomo):
            return hechos.get(lit.letra)
        if isinstance(lit, Negacion) and isinstance(lit.operando, Atomo):
            val = hechos.get(lit.operando.letra)
            return (not val) if val is not None else None
        return None

    @staticmethod
    def _valor_esperado_literal(lit: Formula) -> Optional[Tuple[str, bool]]:
        lit = MotorInferencia._simplificar_doble_negacion(lit)
        if isinstance(lit, Atomo):
            return lit.letra, True
        if isinstance(lit, Negacion) and isinstance(lit.operando, Atomo):
            return lit.operando.letra, False
        return None

    @staticmethod
    def _texto_literal_verdad(lit: Formula) -> str:
        lit = MotorInferencia._simplificar_doble_negacion(lit)
        if isinstance(lit, Atomo):
            return f"{lit.letra} es V"
        if isinstance(lit, Negacion) and isinstance(lit.operando, Atomo):
            return f"{lit.operando.letra} es F (¬{lit.operando.letra})"
        return str(lit)

    @staticmethod
    def _texto_asignacion(lit: Formula) -> str:
        lit = MotorInferencia._simplificar_doble_negacion(lit)
        if isinstance(lit, Atomo):
            return f"{lit.letra} = V"
        if isinstance(lit, Negacion) and isinstance(lit.operando, Atomo):
            return f"{lit.operando.letra} = F (¬{lit.operando.letra})"
        return str(lit)

    def _construir_hechos_iniciales(self) -> Tuple[Dict[str, bool], Dict[str, str], List[str]]:
        hechos: Dict[str, bool] = {}
        origen: Dict[str, str] = {}
        contradicciones: List[str] = []

        for codigo, lit in self.hechos_iniciales_literales:
            par = self._valor_esperado_literal(lit)
            if par is None:
                continue
            letra, val = par
            if letra in hechos and hechos[letra] != val:
                contradicciones.append(
                    f"Contradicción inicial en '{letra}': ya era {'V' if hechos[letra] else 'F'} y {codigo} afirma {'V' if val else 'F'}."
                )
            elif letra not in hechos:
                hechos[letra] = val
                origen[letra] = f"Hecho inicial ({codigo})"

        return hechos, origen, contradicciones

    def encadenamiento_adelante(self) -> Dict[str, object]:
        """Deduce todo lo posible desde los hechos iniciales registrando el orden de disparo."""
        hechos, origen, contradicciones = self._construir_hechos_iniciales()
        hechos_iniciales_copia = dict(hechos)
        disparos: List[str] = []
        reglas_disparadas: Set[str] = set()

        hubo_cambio = True
        while hubo_cambio:
            hubo_cambio = False
            for regla in self.reglas:
                if regla.codigo in reglas_disparadas:
                    continue

                if all(self._se_cumple_literal(p, hechos) is True for p in regla.premisas):
                    reglas_disparadas.add(regla.codigo)
                    condiciones_str = " y ".join(self._texto_literal_verdad(p) for p in regla.premisas)
                    conclusiones_str = ", ".join(self._texto_asignacion(c) for c in regla.conclusiones)
                    disparos.append(f"{regla.codigo} se dispara porque {condiciones_str} → {conclusiones_str}")

                    for cons in regla.conclusiones:
                        par = self._valor_esperado_literal(cons)
                        if par is None:
                            continue
                        letra, val = par
                        if letra in hechos:
                            if hechos[letra] != val:
                                contradicciones.append(
                                    f"Contradicción al disparar {regla.codigo}: '{letra}' ya era "
                                    f"{'V' if hechos[letra] else 'F'} pero {regla.codigo} deduce {'V' if val else 'F'}."
                                )
                        else:
                            hechos[letra] = val
                            origen[letra] = f"Deducido por {regla.codigo} ({regla.formula})"
                            hubo_cambio = True

        return {
            "hechos_iniciales": hechos_iniciales_copia,
            "hechos": hechos,
            "origen": origen,
            "disparos": disparos,
            "contradicciones": contradicciones,
        }

    def encadenamiento_atras(self, meta_texto: str) -> Dict[str, object]:
        """
        Demuestra una meta partiendo ÚNICAMENTE de los hechos iniciales y
        buscando recursivamente las reglas y submetas que la justifican.
        """
        meta_form, meta_limpia = self.analizador.consultar_meta(meta_texto)
        hechos_iniciales, origen_inicial, contradicciones = self._construir_hechos_iniciales()

        if meta_form is None:
            return {
                "meta_texto": meta_texto,
                "meta_formula": None,
                "demostrada": False,
                "traza": [
                    f"✘ La proposición «{meta_limpia or meta_texto}» no existe en las reglas ni hechos de la base actual."
                ],
                "contradicciones": contradicciones,
            }

        traza: List[str] = []
        en_pila: Set[str] = set()
        demostrados_cache: Dict[str, bool] = {}

        def demostrar(objetivo: Formula, nivel: int = 0) -> bool:
            objetivo = self._simplificar_doble_negacion(objetivo)
            sangria = "  " * nivel
            desc = self.analizador.describir_formula_es(objetivo)
            clave = str(objetivo)

            if clave in demostrados_cache:
                if demostrados_cache[clave]:
                    traza.append(f"{sangria}✔ Submeta {objetivo} ({desc}) ya fue demostrada previamente.")
                return demostrados_cache[clave]

            if clave in en_pila:
                traza.append(f"{sangria}• Ciclo detectado al evaluar {objetivo} ({desc}); se detiene esta ruta.")
                return False

            # 1. Comprobar SOLO contra los hechos iniciales explícitos
            estado_inicial = self._se_cumple_literal(objetivo, hechos_iniciales)
            if estado_inicial is True:
                par = self._valor_esperado_literal(objetivo)
                nota_origen = origen_inicial.get(par[0], "Hecho inicial") if par else "Hecho inicial"
                traza.append(f"{sangria}✔ {objetivo} ({desc}) se cumple directamente como {nota_origen}.")
                demostrados_cache[clave] = True
                return True
            if estado_inicial is False:
                traza.append(f"{sangria}✘ {objetivo} ({desc}) es FALSA porque contradice un hecho inicial.")
                demostrados_cache[clave] = False
                return False

            # 2. Buscar reglas cuyo consecuente contenga al objetivo
            reglas_candidatas = [r for r in self.reglas if objetivo in r.conclusiones]
            if not reglas_candidatas:
                traza.append(f"{sangria}✘ No existe ningún hecho inicial ni regla que concluya {objetivo} ({desc}).")
                demostrados_cache[clave] = False
                return False

            en_pila.add(clave)
            for regla in reglas_candidatas:
                submetas_txt = ", ".join(
                    f"{p} ({self.analizador.describir_formula_es(p)})" for p in regla.premisas
                )
                traza.append(
                    f"{sangria}→ Para demostrar {objetivo} ({desc}), se intenta {regla.codigo} [{regla.formula}] "
                    f"→ submeta(s): {submetas_txt}"
                )

                todas_ok = True
                for submeta in regla.premisas:
                    if not demostrar(submeta, nivel + 1):
                        todas_ok = False
                        break

                if todas_ok:
                    traza.append(
                        f"{sangria}✔ {regla.codigo} se cumple completa → queda demostrada {objetivo} ({desc})."
                    )
                    en_pila.remove(clave)
                    demostrados_cache[clave] = True
                    return True
                else:
                    traza.append(f"{sangria}✘ {regla.codigo} no pudo justificar {objetivo}.")

            en_pila.remove(clave)
            demostrados_cache[clave] = False
            return False

        exito = demostrar(meta_form, 0)
        return {
            "meta_texto": meta_limpia,
            "meta_formula": meta_form,
            "demostrada": exito,
            "traza": traza,
            "contradicciones": contradicciones,
        }


# ==============================================================================
# 5. INTERFAZ DE VOZ (SOLO HABLA LAS RESPUESTAS + DETECCIÓN SEGURA DE MICRÓFONO)
# ==============================================================================
def listar_microfonos_seguro() -> List[Tuple[int, str]]:
    resultado: List[Tuple[int, str]] = []
    try:
        import speech_recognition as sr
        for idx, nombre in enumerate(sr.Microphone.list_microphone_names()):
            limpio = nombre.encode("latin1", errors="ignore").decode("utf-8", errors="ignore")
            resultado.append((idx, limpio))
    except Exception:
        pass
    return resultado


def buscar_indice_microfono_preferido() -> Optional[int]:
    mics = listar_microfonos_seguro()
    for idx, nombre in mics:
        n = nombre.lower()
        if "razer" in n and ("micr" in n or "input" in n):
            return idx
    for idx, nombre in mics:
        n = nombre.lower()
        if "micr" in n or "input" in n:
            return idx
    return None


class InterfazVoz:
    """
    Escucha por micrófono (SpeechRecognition + PyAudio) y dice SOLO respuestas (pyttsx3).
    """

    def __init__(self, idioma: str = "es-MX", device_index: Optional[int] = None):
        self.idioma = idioma
        self.device_index = device_index
        self.sr_module = None
        self.pyaudio_ok = False
        self.nombre_microfono = "No disponible (teclado)"
        self._tts_lock = threading.Lock()
        self._configurar_microfono(device_index)

    def _configurar_microfono(self, device_index: Optional[int]) -> None:
        self.device_index = device_index
        self.pyaudio_ok = False
        self.nombre_microfono = "No disponible (teclado)"
        try:
            import speech_recognition as sr
            self.sr_module = sr
            mics = listar_microfonos_seguro()
            mapa_mics = dict(mics)
            if self.device_index is not None and self.device_index in mapa_mics:
                self.nombre_microfono = mapa_mics[self.device_index]
            elif mics:
                self.nombre_microfono = "Predeterminado del sistema"

            with sr.Microphone(device_index=self.device_index):
                self.pyaudio_ok = True
        except Exception:
            self.pyaudio_ok = False

    def cambiar_microfono(self, nuevo_idx: Optional[int]) -> bool:
        self._configurar_microfono(nuevo_idx)
        return self.pyaudio_ok

    def responder_voz(self, texto: str, en_hilo: bool = False) -> None:
        """Reproduce en voz únicamente la respuesta final (sin bloquear GUI si en_hilo=True)."""
        def _hablar():
            with self._tts_lock:
                try:
                    try:
                        import pythoncom  # type: ignore
                        pythoncom.CoInitialize()
                    except Exception:
                        pass
                    import pyttsx3
                    engine = pyttsx3.init()
                    engine.setProperty("rate", 175)
                    for voz in engine.getProperty("voices"):
                        nom = (getattr(voz, "name", "") or "").lower()
                        lang = str(getattr(voz, "languages", "")).lower()
                        if "spanish" in nom or "español" in nom or "es" in lang:
                            engine.setProperty("voice", voz.id)
                            break
                    engine.say(texto)
                    engine.runAndWait()
                    engine.stop()
                except Exception as e:
                    print(f"  [Aviso TTS]: {e}")

        print(f"  🔊 [RESPUESTA]: {texto}")
        if en_hilo:
            threading.Thread(target=_hablar, daemon=True).start()
        else:
            _hablar()

    def escuchar_microfono(self) -> Tuple[Optional[str], Optional[str]]:
        """
        Captura voz del micrófono.
        Retorna: (texto_reconocido, mensaje_error)
        """
        if self.sr_module is None or not self.pyaudio_ok:
            return None, "Micrófono/PyAudio no disponible."

        sr = self.sr_module
        recognizer = sr.Recognizer()
        recognizer.pause_threshold = 0.8
        recognizer.dynamic_energy_threshold = True

        try:
            with sr.Microphone(device_index=self.device_index) as source:
                recognizer.adjust_for_ambient_noise(source, duration=0.4)
                audio = recognizer.listen(source, timeout=8, phrase_time_limit=12)
            texto = recognizer.recognize_google(audio, language=self.idioma).strip()
            return texto, None
        except sr.WaitTimeoutError:
            return None, "No se detectó voz en el tiempo de espera."
        except sr.UnknownValueError:
            return None, "No se entendió lo que dijiste. Intenta hablar más claro."
        except sr.RequestError as e:
            return None, f"Error de conexión con reconocimiento de voz: {e}"
        except Exception as e:
            return None, f"Error de audio: {e}"

    def escuchar_consola(self, prompt_texto: str = "Habla ahora") -> str:
        if self.sr_module is not None and self.pyaudio_ok:
            print(f"  🎤 {prompt_texto} [{self.nombre_microfono}]... (habla ahora)")
            texto, err = self.escuchar_microfono()
            if texto:
                print(f"  📝 [RECONOCIDO]: «{texto}»")
                return texto
            print(f"  ⚠ {err}")
        return input(f"  ⌨️ {prompt_texto}: ").strip()


# ==============================================================================
# 6. RENDERIZADOR VISUAL 2D DEL ÁRBOL EN CONSOLA (UNICODE BOX TREE)
# ==============================================================================
class RenderizadorArbolConsola:
    """Dibuja el árbol semántico jerárquicamente en 2D con cajas y flechas Unicode."""

    @classmethod
    def renderizar(cls, raiz: NodoTableau) -> str:
        lineas, _ = cls._renderizar_subarbol(raiz)
        return "\n".join(lineas)

    @classmethod
    def _crear_caja_nodo(cls, nodo: NodoTableau) -> Tuple[List[str], int]:
        lineas_contenido = [item.texto_mostrar() for item in nodo.items]

        if nodo.es_hoja():
            if nodo.cerrada:
                lineas_contenido.append(f"✕ CERRADA ({nodo.atomo_contradiccion} y ¬{nodo.atomo_contradiccion})")
            else:
                modelo = nodo.obtener_modelo()
                asig = ", ".join(f"{k}={v}" for k, v in sorted(modelo.items()))
                lineas_contenido.append("◯ ABIERTA")
                lineas_contenido.append(f"  {{{asig}}}")

        ancho_interno = max(len(l) for l in lineas_contenido)
        borde_sup = "┌─" + "─" * ancho_interno + "─┐"
        cuerpo = ["│ " + l.ljust(ancho_interno) + " │" for l in lineas_contenido]
        borde_inf = "└─" + "─" * ancho_interno + "─┘"

        caja = [borde_sup] + cuerpo + [borde_inf]
        ancho_total = ancho_interno + 4
        return caja, ancho_total // 2

    @classmethod
    def _renderizar_subarbol(cls, nodo: NodoTableau) -> Tuple[List[str], int]:
        caja, centro_caja = cls._crear_caja_nodo(nodo)
        ancho_caja = len(caja[0])

        if not nodo.hijos:
            return caja, centro_caja

        if len(nodo.hijos) == 1:
            lineas_hijo, centro_hijo = cls._renderizar_subarbol(nodo.hijos[0])
            ancho_hijo = len(lineas_hijo[0])

            centro_comun = max(centro_caja, centro_hijo)
            pad_izq_caja = centro_comun - centro_caja
            pad_izq_hijo = centro_comun - centro_hijo

            ancho_total = max(pad_izq_caja + ancho_caja, pad_izq_hijo + ancho_hijo)

            caja_alineada = [(" " * pad_izq_caja + l).ljust(ancho_total) for l in caja]
            ultima = list(caja_alineada[-1])
            ultima[centro_comun] = "┬"
            caja_alineada[-1] = "".join(ultima)

            flecha = (" " * centro_comun + "▼").ljust(ancho_total)
            hijo_alineado = [(" " * pad_izq_hijo + l).ljust(ancho_total) for l in lineas_hijo]

            return caja_alineada + [flecha] + hijo_alineado, centro_comun

        izq_lineas, izq_centro = cls._renderizar_subarbol(nodo.hijos[0])
        der_lineas, der_centro = cls._renderizar_subarbol(nodo.hijos[1])

        ancho_izq = len(izq_lineas[0])
        ancho_der = len(der_lineas[0])
        separacion = 4

        altura_max = max(len(izq_lineas), len(der_lineas))
        izq_padded = izq_lineas + [" " * ancho_izq] * (altura_max - len(izq_lineas))
        der_padded = der_lineas + [" " * ancho_der] * (altura_max - len(der_lineas))

        hijos_combinados = [l + (" " * separacion) + r for l, r in zip(izq_padded, der_padded)]

        c1 = izq_centro
        c2 = ancho_izq + separacion + der_centro
        punto_medio = (c1 + c2) // 2

        if centro_caja > punto_medio:
            desplazamiento = centro_caja - punto_medio
            hijos_combinados = [" " * desplazamiento + l for l in hijos_combinados]
            c1 += desplazamiento
            c2 += desplazamiento
            punto_medio += desplazamiento
            pad_izq_caja = 0
        else:
            pad_izq_caja = punto_medio - centro_caja

        ancho_total = max(pad_izq_caja + ancho_caja, len(hijos_combinados[0]))

        caja_alineada = [(" " * pad_izq_caja + l).ljust(ancho_total) for l in caja]
        ultima = list(caja_alineada[-1])
        ultima[punto_medio] = "┬"
        caja_alineada[-1] = "".join(ultima)

        hijos_alineados = [l.ljust(ancho_total) for l in hijos_combinados]

        linea_rama = [" "] * ancho_total
        linea_rama[c1] = "┌"
        for i in range(c1 + 1, c2):
            linea_rama[i] = "─"
        linea_rama[c2] = "┐"
        linea_rama[punto_medio] = "┴"

        linea_flechas = [" "] * ancho_total
        linea_flechas[c1] = "▼"
        linea_flechas[c2] = "▼"

        return (
            caja_alineada + ["".join(linea_rama), "".join(linea_flechas)] + hijos_alineados,
            punto_medio,
        )


# ==============================================================================
# 7. INTERFAZ GRÁFICA COMPLETA (TKINTER: ÁRBOL + ADELANTE + ATRÁS + VOZ)
# ==============================================================================
def abrir_visor_grafico(voz: InterfazVoz):
    """Ventana interactiva completa con Árbol Semántico, Encadenamiento Adelante/Atrás, Voz y Escenarios."""
    try:
        import tkinter as tk
        from tkinter import ttk, messagebox
    except ImportError:
        print("Tkinter no está instalado en este entorno. Usa las opciones en consola.")
        return

    nombre_inicial, reglas_iniciales = GestorEscenarios.obtener_ultimo_escenario()

    ventana = tk.Tk()
    ventana.title(f"Motor Lógico Completo (Tableaux + Inferencia + Voz) — {nombre_inicial}")
    ventana.geometry("1280x880")
    ventana.configure(bg="#f8fafc")

    # --------------------------------------------------------------------------
    # BARRA 1: Escenarios guardados + Micrófono
    # --------------------------------------------------------------------------
    barra_esc = tk.Frame(ventana, bg="#cbd5e1", padx=10, pady=6)
    barra_esc.pack(fill=tk.X)

    tk.Label(barra_esc, text="📂 Escenario:", bg="#cbd5e1", fg="#0f172a", font=("Consolas", 10, "bold")).pack(side=tk.LEFT)

    nombres_guardados = [n for n, _ in GestorEscenarios.listar_escenarios()]
    combo_esc = ttk.Combobox(barra_esc, values=nombres_guardados, width=30, font=("Consolas", 9), state="readonly")
    if nombre_inicial in nombres_guardados:
        combo_esc.set(nombre_inicial)
    elif nombres_guardados:
        combo_esc.set(nombres_guardados[0])
    combo_esc.pack(side=tk.LEFT, padx=4)

    tk.Label(barra_esc, text="Nombre:", bg="#cbd5e1", fg="#0f172a", font=("Consolas", 10, "bold")).pack(side=tk.LEFT, padx=(8, 2))
    entry_nombre = tk.Entry(barra_esc, width=24, font=("Consolas", 9))
    entry_nombre.insert(0, nombre_inicial)
    entry_nombre.pack(side=tk.LEFT, padx=4)

    # Selector de micrófono en la misma barra
    mics_lista = listar_microfonos_seguro()
    opciones_mic = [f"{i}: {nom[:32]}" for i, nom in mics_lista] if mics_lista else ["Sin micrófono"]
    tk.Label(barra_esc, text="🎤 Mic:", bg="#cbd5e1", fg="#0f172a", font=("Consolas", 9, "bold")).pack(side=tk.RIGHT, padx=(8, 2))
    combo_mic = ttk.Combobox(barra_esc, values=opciones_mic, width=24, font=("Consolas", 8), state="readonly")
    if mics_lista:
        actual_str = next((f"{i}: {nom[:32]}" for i, nom in mics_lista if i == voz.device_index), opciones_mic[0])
        combo_mic.set(actual_str)
    else:
        combo_mic.set("Sin micrófono")
    combo_mic.pack(side=tk.RIGHT, padx=4)

    # --------------------------------------------------------------------------
    # BARRA 2: Editor de Reglas + Botones principales
    # --------------------------------------------------------------------------
    panel_sup = tk.Frame(ventana, bg="#e2e8f0", padx=12, pady=6)
    panel_sup.pack(fill=tk.X)

    lbl_estado = tk.Label(
        panel_sup,
        text="Escribe o dicta tus reglas/hechos en español (una línea por regla):",
        bg="#e2e8f0",
        fg="#0f172a",
        font=("Consolas", 10, "bold"),
    )
    lbl_estado.pack(anchor="w")

    frame_editor = tk.Frame(panel_sup, bg="#e2e8f0")
    frame_editor.pack(fill=tk.X, pady=4)

    txt_reglas = tk.Text(frame_editor, height=5, font=("Consolas", 11), bg="#ffffff", fg="#0f172a")
    txt_reglas.pack(side=tk.LEFT, fill=tk.X, expand=True)
    txt_reglas.insert("1.0", "\n".join(reglas_iniciales))

    frame_btns = tk.Frame(frame_editor, bg="#e2e8f0")
    frame_btns.pack(side=tk.LEFT, padx=(10, 0))

    # --------------------------------------------------------------------------
    # BARRA 3: Meta para Encadenamiento hacia Atrás + Voz
    # --------------------------------------------------------------------------
    barra_meta = tk.Frame(panel_sup, bg="#dbeafe", padx=8, pady=6)
    barra_meta.pack(fill=tk.X, pady=(4, 0))

    tk.Label(
        barra_meta,
        text="🎯 Meta (Encadenamiento Atrás):",
        bg="#dbeafe",
        fg="#1e3a8a",
        font=("Consolas", 10, "bold"),
    ).pack(side=tk.LEFT)

    entry_meta = tk.Entry(barra_meta, width=36, font=("Consolas", 10))
    entry_meta.insert(0, "¿voy a trabajar?")
    entry_meta.pack(side=tk.LEFT, padx=6)

    # --------------------------------------------------------------------------
    # ZONA DE RESULTADOS CON PESTAÑAS (Árbol Semántico vs Encadenamiento)
    # --------------------------------------------------------------------------
    notebook = ttk.Notebook(ventana)
    notebook.pack(fill=tk.BOTH, expand=True, padx=8, pady=6)

    tab_arbol = tk.Frame(notebook, bg="#ffffff")
    tab_inferencia = tk.Frame(notebook, bg="#0f172a")
    notebook.add(tab_arbol, text="  🌳 Árbol Semántico (Tableaux)  ")
    notebook.add(tab_inferencia, text="  ⚙️ Encadenamiento (Adelante / Atrás)  ")

    # -- Contenido Pestaña 1: Resumen + Canvas del Árbol --
    txt_info_arbol = tk.Text(
        tab_arbol,
        height=6,
        font=("Consolas", 10),
        bg="#0f172a",
        fg="#f8fafc",
        padx=10,
        pady=6,
    )
    txt_info_arbol.pack(fill=tk.X)

    frame_canvas = tk.Frame(tab_arbol, bg="#ffffff")
    frame_canvas.pack(fill=tk.BOTH, expand=True)

    hbar = tk.Scrollbar(frame_canvas, orient=tk.HORIZONTAL)
    hbar.pack(side=tk.BOTTOM, fill=tk.X)
    vbar = tk.Scrollbar(frame_canvas, orient=tk.VERTICAL)
    vbar.pack(side=tk.RIGHT, fill=tk.Y)

    canvas = tk.Canvas(frame_canvas, bg="#ffffff", xscrollcommand=hbar.set, yscrollcommand=vbar.set)
    canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
    hbar.config(command=canvas.xview)
    vbar.config(command=canvas.yview)

    # -- Contenido Pestaña 2: Salida detallada de Adelante y Atrás --
    scroll_inf = tk.Scrollbar(tab_inferencia)
    scroll_inf.pack(side=tk.RIGHT, fill=tk.Y)
    txt_inferencia = tk.Text(
        tab_inferencia,
        font=("Consolas", 11),
        bg="#0f172a",
        fg="#e2e8f0",
        padx=14,
        pady=10,
        yscrollcommand=scroll_inf.set,
    )
    txt_inferencia.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
    scroll_inf.config(command=txt_inferencia.yview)

    # --------------------------------------------------------------------------
    # FUNCIONES AUXILIARES DE LA GUI
    # --------------------------------------------------------------------------
    def obtener_reglas_gui() -> List[str]:
        return [l.strip() for l in txt_reglas.get("1.0", tk.END).splitlines() if l.strip()]

    def actualizar_combo_escenarios(seleccionar: Optional[str] = None):
        lista = [n for n, _ in GestorEscenarios.listar_escenarios()]
        combo_esc["values"] = lista
        if seleccionar and seleccionar in lista:
            combo_esc.set(seleccionar)

    def escribir_texto_widget(widget: tk.Text, contenido: str):
        widget.config(state=tk.NORMAL)
        widget.delete("1.0", tk.END)
        widget.insert("1.0", contenido)
        widget.config(state=tk.DISABLED)

    def calcular_ancho_subarbol(nodo: NodoTableau) -> int:
        if not nodo.hijos:
            return 260
        return sum(calcular_ancho_subarbol(h) for h in nodo.hijos) + 40 * (len(nodo.hijos) - 1)

    def dibujar_nodo(nodo: NodoTableau, x_centro: int, y_top: int):
        lineas = [item.texto_mostrar() for item in nodo.items]
        color_fondo = "#f1f5f9"
        color_borde = "#475569"

        if nodo.es_hoja():
            if nodo.cerrada:
                lineas.append(f"✕ CERRADA ({nodo.atomo_contradiccion} y ¬{nodo.atomo_contradiccion})")
                color_fondo = "#fee2e2"
                color_borde = "#dc2626"
            else:
                asig = ", ".join(f"{k} = {v}" for k, v in sorted(nodo.obtener_modelo().items()))
                lineas.append(f"◯ ABIERTA: {asig}")
                color_fondo = "#dcfce7"
                color_borde = "#16a34a"

        ancho_caja = max(220, max(len(l) for l in lineas) * 8 + 28)
        alto_caja = len(lineas) * 20 + 18

        x1 = x_centro - ancho_caja // 2
        y1 = y_top
        x2 = x_centro + ancho_caja // 2
        y2 = y_top + alto_caja

        canvas.create_rectangle(x1, y1, x2, y2, fill=color_fondo, outline=color_borde, width=2)
        for i, linea in enumerate(lineas):
            canvas.create_text(
                x_centro,
                y1 + 14 + i * 20,
                text=linea,
                font=("Consolas", 10, "bold" if "✕" in linea or "◯" in linea else "normal"),
                fill="#0f172a",
            )

        if nodo.hijos:
            ancho_total_hijos = calcular_ancho_subarbol(nodo)
            x_cursor = x_centro - ancho_total_hijos // 2
            y_siguiente = y2 + 55

            for h in nodo.hijos:
                w_h = calcular_ancho_subarbol(h)
                x_hijo = x_cursor + w_h // 2
                canvas.create_line(x_centro, y2, x_hijo, y_siguiente, arrow=tk.LAST, width=2, fill="#334155")
                dibujar_nodo(h, x_hijo, y_siguiente)
                x_cursor += w_h + 40

    def resolver_arbol(registrar_ultimo: bool = True, cambiar_pestana: bool = True):
        canvas.delete("all")
        lineas_texto = obtener_reglas_gui()
        if not lineas_texto:
            messagebox.showwarning("Aviso", "Escribe al menos una regla en español.")
            return

        nombre_act = entry_nombre.get().strip() or "Escenario actual"
        if registrar_ultimo:
            GestorEscenarios.registrar_ultimo_visto(nombre_act, lineas_texto)
            ventana.title(f"Motor Lógico Completo — {nombre_act}")

        analizador = AnalizadorLenguajeNatural()
        formulas = [analizador.parsear(r) for r in lineas_texto]
        motor = MotorTableau(formulas)
        motor.construir()

        atomos_str = "  |  ".join(
            f"{letra} = «{sig}»" for letra, sig in sorted(analizador.letra_a_significado.items())
        )
        reglas_str = "  |  ".join(f"R{i}: {f}" for i, f in enumerate(formulas, 1))

        hojas = motor.raiz.obtener_todas_las_hojas()
        abiertas = [h for h in hojas if not h.cerrada]
        cerradas = [h for h in hojas if h.cerrada]

        resumen = [
            f"TABLA DE ÁTOMOS : {atomos_str}",
            f"FÓRMULAS LÓGICAS: {reglas_str}",
            f"RAMAS DEL ÁRBOL : {len(cerradas)} cerrada(s) (✕) y {len(abiertas)} abierta(s) (◯)",
        ]
        if abiertas:
            modelos_lista = [
                f"Modelo {idx}: {{" + ", ".join(f"{k} = {v}" for k, v in sorted(h.obtener_modelo().items())) + "}"
                for idx, h in enumerate(abiertas, 1)
            ]
            resumen.append(f"CONCLUSIÓN      : CONSISTENTE -> {' ; '.join(modelos_lista)}")
        else:
            resumen.append("CONCLUSIÓN      : INCONSISTENTE / CONTRADICTORIA (Todas las ramas cerradas ✕)")

        escribir_texto_widget(txt_info_arbol, "\n".join(resumen))

        ancho_req = max(1180, calcular_ancho_subarbol(motor.raiz) + 120)
        dibujar_nodo(motor.raiz, ancho_req // 2, 25)
        canvas.configure(scrollregion=canvas.bbox("all"))
        if cambiar_pestana:
            notebook.select(tab_arbol)

    def ejecutar_adelante_gui(hablar_respuesta: bool = False):
        lineas_texto = obtener_reglas_gui()
        if not lineas_texto:
            messagebox.showwarning("Aviso", "Escribe al menos una regla o hecho.")
            return

        nombre_act = entry_nombre.get().strip() or "Escenario actual"
        GestorEscenarios.registrar_ultimo_visto(nombre_act, lineas_texto)

        analizador = AnalizadorLenguajeNatural()
        motor = MotorInferencia(lineas_texto, analizador)
        res = motor.encadenamiento_adelante()

        salida = ["═" * 78, "  ENCADENAMIENTO HACIA ADELANTE", "═" * 78]
        salida.append("\n[1] TABLA DE ÁTOMOS:")
        for letra, sig in sorted(analizador.letra_a_significado.items()):
            salida.append(f"  {letra} = «{sig}»")

        salida.append("\n[2] BASE DE CONOCIMIENTO FORMALIZADA:")
        for cod, txt, form in motor.formulas_todas:
            salida.append(f"  {cod}: «{txt}»  ==>  {form}")

        disparos: List[str] = res["disparos"]  # type: ignore
        salida.append("\n[3] ORDEN EN QUE SE DISPARA CADA REGLA:")
        if disparos:
            for idx, d in enumerate(disparos, 1):
                salida.append(f"  {idx}. {d}")
        else:
            salida.append("  • No se disparó ninguna regla adicional con los hechos actuales.")

        hechos: Dict[str, bool] = res["hechos"]  # type: ignore
        origen: Dict[str, str] = res["origen"]  # type: ignore
        salida.append("\n[4] HECHOS CONCLUIDOS FINALES:")
        frases_voz: List[str] = []
        for letra in sorted(analizador.letra_a_significado.keys()):
            sig = analizador.letra_a_significado[letra]
            if letra in hechos:
                v_str = "V" if hechos[letra] else "F"
                salida.append(f"  • {letra} = {v_str} («{sig}») — {origen.get(letra, '')}")
                frases_voz.append(f"{sig} es {'verdadero' if hechos[letra] else 'falso'}")
            else:
                salida.append(f"  • {letra} = desconocido («{sig}»)")

        contradicciones: List[str] = res["contradicciones"]  # type: ignore
        if contradicciones:
            salida.append("\n[⚠] CONTRADICCIONES DETECTADAS:")
            for c in contradicciones:
                salida.append(f"  • {c}")

        escribir_texto_widget(txt_inferencia, "\n".join(salida))
        notebook.select(tab_inferencia)

        if hablar_respuesta:
            if contradicciones:
                voz.responder_voz("Se detectó una contradicción en la base de conocimiento.", en_hilo=True)
            elif frases_voz:
                voz.responder_voz(". ".join(frases_voz) + ".", en_hilo=True)
            else:
                voz.responder_voz("No se pudo deducir ningún hecho nuevo.", en_hilo=True)

    def ejecutar_atras_gui(meta_override: Optional[str] = None, hablar_respuesta: bool = False):
        lineas_texto = obtener_reglas_gui()
        if not lineas_texto:
            messagebox.showwarning("Aviso", "Escribe al menos una regla o hecho.")
            return

        meta = (meta_override if meta_override is not None else entry_meta.get()).strip()
        if not meta:
            messagebox.showwarning("Aviso", "Escribe una meta para demostrar (ej. '¿voy a trabajar?').")
            return

        if meta_override is not None:
            entry_meta.delete(0, tk.END)
            entry_meta.insert(0, meta)

        analizador = AnalizadorLenguajeNatural()
        motor = MotorInferencia(lineas_texto, analizador)
        res = motor.encadenamiento_atras(meta)

        salida = ["═" * 78, f"  ENCADENAMIENTO HACIA ATRÁS — META: «{meta}»", "═" * 78]
        salida.append("\n[1] TABLA DE ÁTOMOS:")
        for letra, sig in sorted(analizador.letra_a_significado.items()):
            salida.append(f"  {letra} = «{sig}»")

        salida.append("\n[2] BASE DE CONOCIMIENTO FORMALIZADA:")
        for cod, txt, form in motor.formulas_todas:
            salida.append(f"  {cod}: «{txt}»  ==>  {form}")

        meta_form = res["meta_formula"]
        salida.append(f"\n[3] CADENA DE DEMOSTRACIÓN (Meta: {meta_form if meta_form else 'no registrada'}):")
        for linea in res["traza"]:  # type: ignore
            salida.append(f"  {linea}")

        demostrada: bool = res["demostrada"]  # type: ignore
        meta_limpia = res["meta_texto"] or meta
        if demostrada:
            salida.append(f"\n  ✅ CONCLUSIÓN: La meta «{meta_limpia}» ({meta_form}) SÍ se puede demostrar.")
            texto_voz = f"Sí se puede demostrar que {meta_limpia}."
        else:
            salida.append(f"\n  ❌ CONCLUSIÓN: La meta «{meta_limpia}» NO se puede demostrar.")
            texto_voz = f"No se puede demostrar que {meta_limpia}."

        escribir_texto_widget(txt_inferencia, "\n".join(salida))
        notebook.select(tab_inferencia)

        if hablar_respuesta:
            voz.responder_voz(texto_voz, en_hilo=True)

    # -- Acciones de voz en segundo plano (no congelan Tkinter) --
    def accion_dictar_regla_voz():
        if not voz.pyaudio_ok:
            messagebox.showwarning("Micrófono no listo", "No se detectó micrófono/PyAudio activo.")
            return
        lbl_estado.config(text="🎤 Escuchando nueva regla o hecho... habla ahora.", fg="#dc2626")

        def _worker():
            texto, err = voz.escuchar_microfono()

            def _en_ui():
                lbl_estado.config(text="Escribe o dicta tus reglas/hechos en español (una línea por regla):", fg="#0f172a")
                if texto:
                    actual = txt_reglas.get("1.0", tk.END).strip()
                    if actual:
                        txt_reglas.insert(tk.END, "\n" + texto)
                    else:
                        txt_reglas.insert("1.0", texto)
                    resolver_arbol(registrar_ultimo=True, cambiar_pestana=False)
                    voz.responder_voz(f"Agregado: {texto}.", en_hilo=True)
                else:
                    messagebox.showinfo("Voz", err or "No se reconoció texto.")

            ventana.after(0, _en_ui)

        threading.Thread(target=_worker, daemon=True).start()

    def accion_preguntar_meta_voz():
        if not voz.pyaudio_ok:
            messagebox.showwarning("Micrófono no listo", "No se detectó micrófono/PyAudio activo.")
            return
        lbl_estado.config(text="🎤 Escuchando tu pregunta/meta... habla ahora.", fg="#dc2626")

        def _worker():
            texto, err = voz.escuchar_microfono()

            def _en_ui():
                lbl_estado.config(text="Escribe o dicta tus reglas/hechos en español (una línea por regla):", fg="#0f172a")
                if texto:
                    ejecutar_atras_gui(meta_override=texto, hablar_respuesta=True)
                else:
                    messagebox.showinfo("Voz", err or "No se reconoció la pregunta.")

            ventana.after(0, _en_ui)

        threading.Thread(target=_worker, daemon=True).start()

    # -- Acciones de escenarios y micrófono --
    def accion_cargar_escenario(_event=None):
        elegido = combo_esc.get().strip()
        if not elegido:
            return
        reglas = GestorEscenarios.cargar_escenario_por_nombre(elegido)
        if reglas:
            txt_reglas.delete("1.0", tk.END)
            txt_reglas.insert("1.0", "\n".join(reglas))
            entry_nombre.delete(0, tk.END)
            entry_nombre.insert(0, elegido)
            resolver_arbol(registrar_ultimo=True, cambiar_pestana=True)

    def accion_guardar_escenario():
        nombre_nuevo = entry_nombre.get().strip()
        if not nombre_nuevo:
            messagebox.showwarning("Falta nombre", "Escribe un nombre para guardar el escenario.")
            return
        reglas = obtener_reglas_gui()
        if not reglas:
            messagebox.showwarning("Sin reglas", "Escribe al menos una regla antes de guardar.")
            return
        GestorEscenarios.guardar_escenario_con_nombre(nombre_nuevo, reglas)
        actualizar_combo_escenarios(seleccionar=nombre_nuevo)
        resolver_arbol(registrar_ultimo=True, cambiar_pestana=False)
        messagebox.showinfo("Guardado", f"Escenario «{nombre_nuevo}» guardado correctamente.")

    def accion_eliminar_escenario():
        elegido = combo_esc.get().strip()
        if not elegido:
            return
        if messagebox.askyesno("Eliminar", f"¿Eliminar el escenario «{elegido}»?"):
            GestorEscenarios.eliminar_escenario(elegido)
            actualizar_combo_escenarios()
            vals = combo_esc["values"]
            if vals:
                combo_esc.set(vals[0])

    def accion_cambiar_mic(_event=None):
        sel = combo_mic.get()
        if ":" in sel:
            idx_str = sel.split(":", 1)[0].strip()
            if idx_str.isdigit():
                ok = voz.cambiar_microfono(int(idx_str))
                lbl_estado.config(
                    text=f"🎤 Micrófono seleccionado: {voz.nombre_microfono} ({'listo' if ok else 'error'})",
                    fg="#0f172a",
                )

    # -- Enlazar botones a las barras --
    tk.Button(barra_esc, text="📥 Cargar", command=accion_cargar_escenario, bg="#0284c7", fg="#ffffff", font=("Consolas", 9, "bold"), padx=6).pack(side=tk.LEFT, padx=2)
    tk.Button(barra_esc, text="💾 Guardar", command=accion_guardar_escenario, bg="#16a34a", fg="#ffffff", font=("Consolas", 9, "bold"), padx=6).pack(side=tk.LEFT, padx=2)
    tk.Button(barra_esc, text="🗑️", command=accion_eliminar_escenario, bg="#dc2626", fg="#ffffff", font=("Consolas", 9), padx=5).pack(side=tk.LEFT, padx=2)

    tk.Button(frame_btns, text="🌳 Construir Árbol", command=lambda: resolver_arbol(True, True), bg="#2563eb", fg="#ffffff", font=("Consolas", 10, "bold"), width=20, pady=4).pack(pady=2)
    tk.Button(frame_btns, text="⏩ Encad. Adelante", command=lambda: ejecutar_adelante_gui(False), bg="#0d9488", fg="#ffffff", font=("Consolas", 10, "bold"), width=20, pady=4).pack(pady=2)
    tk.Button(frame_btns, text="🎤 Dictar Regla/Hecho", command=accion_dictar_regla_voz, bg="#7c3aed", fg="#ffffff", font=("Consolas", 10, "bold"), width=20, pady=4).pack(pady=2)

    tk.Button(barra_meta, text="⏪ Demostrar Meta (Atrás)", command=lambda: ejecutar_atras_gui(None, False), bg="#1d4ed8", fg="#ffffff", font=("Consolas", 9, "bold"), padx=8).pack(side=tk.LEFT, padx=4)
    tk.Button(barra_meta, text="🎤 Preguntar Meta por Voz", command=accion_preguntar_meta_voz, bg="#9333ea", fg="#ffffff", font=("Consolas", 9, "bold"), padx=8).pack(side=tk.LEFT, padx=4)
    tk.Button(barra_meta, text="🔊 Decir Conclusiones (Adelante)", command=lambda: ejecutar_adelante_gui(True), bg="#0f766e", fg="#ffffff", font=("Consolas", 9, "bold"), padx=8).pack(side=tk.LEFT, padx=4)

    combo_esc.bind("<<ComboboxSelected>>", accion_cargar_escenario)
    combo_mic.bind("<<ComboboxSelected>>", accion_cambiar_mic)

    resolver_arbol(registrar_ultimo=False, cambiar_pestana=True)
    ventana.mainloop()


# ==============================================================================
# 8. REPORTES EN CONSOLA (TABLEAUX + ADELANTE + ATRÁS + VOZ)
# ==============================================================================
def procesar_tableau_consola(titulo: str, reglas_naturales: List[str]):
    print("\n" + "═" * 84)
    print(f"  ÁRBOL SEMÁNTICO — {titulo}")
    print("═" * 84)

    analizador = AnalizadorLenguajeNatural()
    formulas = [analizador.parsear(r) for r in reglas_naturales]

    print("\n[1] TABLA DE ÁTOMOS:")
    for letra, significado in sorted(analizador.letra_a_significado.items()):
        print(f"  {letra} = «{significado}»")

    print("\n[2] REGLAS Y FÓRMULAS:")
    for i, (texto, form) in enumerate(zip(reglas_naturales, formulas), 1):
        print(f"  R{i}: «{texto}»  ==>  {form}")

    motor = MotorTableau(formulas)
    motor.construir()

    print("\n[3] ÁRBOL SEMÁNTICO (✓ = Aplicada, ✕ = Cerrada, ◯ = Abierta):\n")
    for linea in RenderizadorArbolConsola.renderizar(motor.raiz).splitlines():
        print("  " + linea)

    hojas = motor.raiz.obtener_todas_las_hojas()
    abiertas = [h for h in hojas if not h.cerrada]
    cerradas = [h for h in hojas if h.cerrada]
    print(f"\n[4] RESULTADO: {len(cerradas)} cerrada(s) (✕) y {len(abiertas)} abierta(s) (◯)")
    if not abiertas:
        print("  ==> INCONSISTENTE / CONTRADICTORIA.")
    else:
        print("  ==> CONSISTENTE. Modelos:")
        for idx, hoja in enumerate(abiertas, 1):
            asig = ", ".join(f"{k} = {v}" for k, v in sorted(hoja.obtener_modelo().items()))
            print(f"      Modelo {idx}: {asig}")
    print("═" * 84)


def procesar_adelante_consola(reglas_naturales: List[str], voz: Optional[InterfazVoz] = None):
    analizador = AnalizadorLenguajeNatural()
    motor = MotorInferencia(reglas_naturales, analizador)
    res = motor.encadenamiento_adelante()

    print("\n" + "═" * 84)
    print("  ENCADENAMIENTO HACIA ADELANTE")
    print("═" * 84)
    print("\n[1] ÁTOMOS:")
    for letra, sig in sorted(analizador.letra_a_significado.items()):
        print(f"  {letra} = «{sig}»")

    print("\n[2] REGLAS FORMALIZADAS:")
    for cod, txt, form in motor.formulas_todas:
        print(f"  {cod}: «{txt}»  ==>  {form}")

    disparos: List[str] = res["disparos"]  # type: ignore
    print("\n[3] ORDEN DE DISPARO DE REGLAS:")
    if disparos:
        for i, d in enumerate(disparos, 1):
            print(f"  {i}. {d}")
    else:
        print("  • No se disparó ninguna regla adicional.")

    hechos: Dict[str, bool] = res["hechos"]  # type: ignore
    origen: Dict[str, str] = res["origen"]  # type: ignore
    print("\n[4] HECHOS CONCLUIDOS:")
    frases_voz: List[str] = []
    for letra in sorted(analizador.letra_a_significado.keys()):
        sig = analizador.letra_a_significado[letra]
        if letra in hechos:
            v_str = "V" if hechos[letra] else "F"
            print(f"  • {letra} = {v_str} («{sig}») — {origen.get(letra, '')}")
            frases_voz.append(f"{sig} es {'verdadero' if hechos[letra] else 'falso'}")
        else:
            print(f"  • {letra} = desconocido («{sig}»)")

    contradicciones: List[str] = res["contradicciones"]  # type: ignore
    for c in contradicciones:
        print(f"  ⚠ {c}")
    print("═" * 84)

    if voz is not None:
        if contradicciones:
            voz.responder_voz("Se detectó una contradicción en la base de conocimiento.")
        elif frases_voz:
            voz.responder_voz(". ".join(frases_voz) + ".")
        else:
            voz.responder_voz("No hay conclusiones nuevas.")


def procesar_atras_consola(reglas_naturales: List[str], meta: str, voz: Optional[InterfazVoz] = None):
    analizador = AnalizadorLenguajeNatural()
    motor = MotorInferencia(reglas_naturales, analizador)
    res = motor.encadenamiento_atras(meta)

    print("\n" + "═" * 84)
    print(f"  ENCADENAMIENTO HACIA ATRÁS — META: «{meta}»")
    print("═" * 84)
    print("\n[1] ÁTOMOS:")
    for letra, sig in sorted(analizador.letra_a_significado.items()):
        print(f"  {letra} = «{sig}»")

    print("\n[2] CADENA DE REGLAS / SUBMETAS:")
    for linea in res["traza"]:  # type: ignore
        print(f"  {linea}")

    demostrada: bool = res["demostrada"]  # type: ignore
    meta_limpia = res["meta_texto"] or meta
    if demostrada:
        print(f"\n  ✅ CONCLUSIÓN: La meta «{meta_limpia}» SÍ se puede demostrar.")
        if voz is not None:
            voz.responder_voz(f"Sí se puede demostrar que {meta_limpia}.")
    else:
        print(f"\n  ❌ CONCLUSIÓN: La meta «{meta_limpia}» NO se puede demostrar.")
        if voz is not None:
            voz.responder_voz(f"No se puede demostrar que {meta_limpia}.")
    print("═" * 84)


def sesion_voz_consola(reglas_actuales: List[str], voz: InterfazVoz) -> List[str]:
    print("\n  🎙️ Modo de voz activo (solo dice las respuestas).")
    print("  Comandos: 'adelante' | 'atrás' | 'dictar' | 'salir' (o dicta directo una pregunta/regla)")
    reglas = list(reglas_actuales)

    while True:
        cmd = voz.escuchar_consola("Escuchando").lower()
        if not cmd:
            continue
        if "salir" in cmd:
            break
        if "dictar" in cmd or "agregar" in cmd or "regla" in cmd:
            nueva = voz.escuchar_consola("Dicta la regla o hecho")
            if nueva:
                reglas.append(nueva)
                GestorEscenarios.registrar_ultimo_visto("Escenario con Voz", reglas)
                print(f"  ✅ Agregada: «{nueva}»")
            continue
        if "atrás" in cmd or "atras" in cmd or "meta" in cmd or "pregunt" in cmd:
            meta = voz.escuchar_consola("Dicta la meta")
            if meta:
                procesar_atras_consola(reglas, meta, voz=voz)
            continue
        if "adelante" in cmd or "deducir" in cmd or "resolver" in cmd:
            procesar_adelante_consola(reglas, voz=voz)
            continue

        # Si parece pregunta o consulta de hecho existente -> encadenamiento atrás
        if cmd.startswith("¿") or cmd.endswith("?") or not ("si " in cmd and "entonces" in cmd):
            analizador_tmp = AnalizadorLenguajeNatural()
            for r in reglas:
                analizador_tmp.parsear(r)
            meta_f, _ = analizador_tmp.consultar_meta(cmd)
            if meta_f is not None:
                procesar_atras_consola(reglas, cmd, voz=voz)
                continue

        reglas.append(cmd)
        GestorEscenarios.registrar_ultimo_visto("Escenario con Voz", reglas)
        print(f"  ✅ Agregada: «{cmd}»")
        procesar_adelante_consola(reglas, voz=voz)

    return reglas


# ==============================================================================
# 9. PUNTO DE ENTRADA PRINCIPAL
# ==============================================================================
if __name__ == "__main__":
    idx_mic = buscar_indice_microfono_preferido()
    voz = InterfazVoz(idioma="es-MX", device_index=idx_mic)
    nombre_actual, reglas_actuales = GestorEscenarios.obtener_ultimo_escenario()

    while True:
        print("\n" + "═" * 76)
        print("  MOTOR LÓGICO — ÁRBOL SEMÁNTICO + ENCADENAMIENTO + VOZ (3ER PARCIAL)")
        print(f"  📌 Escenario activo: «{nombre_actual}» ({len(reglas_actuales)} líneas)")
        print(f"  🎤 Micrófono: {voz.nombre_microfono} [idx={voz.device_index}, listo={voz.pyaudio_ok}]")
        print("═" * 76)
        print("  [1] Abrir Interfaz Gráfica completa (Tkinter: Árbol + Adelante + Atrás + Voz)")
        print("  [2] Ver Árbol Semántico (Tableaux) en consola")
        print("  [3] Encadenamiento hacia ADELANTE en consola")
        print("  [4] Encadenamiento hacia ATRÁS en consola (demostrar una meta)")
        print("  [5] Modo VOZ en consola (dictar y escuchar respuestas)")
        print("  [6] Escribir nuevas reglas y guardar escenario con nombre")
        print("  [7] Cargar un escenario guardado")
        print("  [8] Cambiar micrófono manualmente")
        print("  [0] Salir")

        try:
            opcion = input("\n👉 Elige una opción (0-8): ").strip()
        except EOFError:
            break

        if opcion == "1":
            abrir_visor_grafico(voz)
            nombre_actual, reglas_actuales = GestorEscenarios.obtener_ultimo_escenario()

        elif opcion == "2":
            procesar_tableau_consola(nombre_actual, reglas_actuales)

        elif opcion == "3":
            procesar_adelante_consola(reglas_actuales)

        elif opcion == "4":
            meta = input("\n🎯 Escribe la meta a demostrar (ej. '¿voy a trabajar?'): ").strip()
            if meta:
                procesar_atras_consola(reglas_actuales, meta)

        elif opcion == "5":
            reglas_actuales = sesion_voz_consola(reglas_actuales, voz)
            nombre_actual, reglas_actuales = GestorEscenarios.obtener_ultimo_escenario()

        elif opcion == "6":
            print("\nEscribe tus reglas/hechos una por línea (Enter vacío para terminar):")
            nuevas: List[str] = []
            while True:
                linea = input(f"  R{len(nuevas) + 1}: ").strip()
                if not linea:
                    break
                nuevas.append(linea)
            if nuevas:
                nom = input("  ✏️ Nombre para guardar (o Enter para temporal): ").strip()
                reglas_actuales = nuevas
                if nom:
                    nombre_actual = nom
                    GestorEscenarios.guardar_escenario_con_nombre(nom, nuevas)
                else:
                    nombre_actual = "Escenario temporal"
                    GestorEscenarios.registrar_ultimo_visto(nombre_actual, nuevas)
                print(f"  ✅ Escenario «{nombre_actual}» actualizado.")

        elif opcion == "7":
            guardados = GestorEscenarios.listar_escenarios()
            for idx, (nom, rgl) in enumerate(guardados, 1):
                print(f"  [{idx}] {nom} ({len(rgl)} líneas)")
            sel = input("  Número de escenario a cargar: ").strip()
            if sel.isdigit() and 1 <= int(sel) <= len(guardados):
                nombre_actual, reglas_actuales = guardados[int(sel) - 1]
                GestorEscenarios.registrar_ultimo_visto(nombre_actual, reglas_actuales)
                print(f"  ✅ Cargado: «{nombre_actual}»")

        elif opcion == "8":
            mics = listar_microfonos_seguro()
            for i, nom in mics:
                print(f"  [{i}] {nom}")
            nuevo_idx = input("  Índice del micrófono a usar: ").strip()
            if nuevo_idx.isdigit():
                ok = voz.cambiar_microfono(int(nuevo_idx))
                print(f"  ✅ Micrófono actualizado: {voz.nombre_microfono} (listo={ok})")

        elif opcion == "0":
            break
        else:
            print("  ⚠ Opción no válida.")