import feedparser
import json
import re
from collections import Counter
from datetime import datetime, timedelta

FEEDS = {
    "Política": "https://g1.globo.com/dynamo/politica/rss2.xml",
    "Economia": "https://g1.globo.com/dynamo/economia/rss2.xml",
    "Esporte": "https://g1.globo.com/dynamo/esporte/rss2.xml",
    "Entretenimento": "https://g1.globo.com/dynamo/pop-arte/rss2.xml",
    "Tecnologia": "https://g1.globo.com/dynamo/tecnologia/rss2.xml",
    "Brasil": "https://g1.globo.com/dynamo/brasil/rss2.xml",
    "Mundo": "https://g1.globo.com/dynamo/mundo/rss2.xml",
    "Ciência e Saúde": "https://g1.globo.com/dynamo/ciencia-e-saude/rss2.xml"
}

STOPWORDS = {
    "de", "da", "do", "das", "dos", "e", "a", "o", "as", "os", "em", "no", "na",
    "nos", "nas", "por", "para", "com", "sem", "sob", "sobre", "um", "uma", "que",
    "se", "ao", "aos", "à", "às", "como", "mais", "mas", "foi", "são", "ser",
    "tem", "após", "diz", "vai", "pode", "novo", "nova", "novos", "novas", "g1",
    "sobre", "entre", "contra", "pela", "pelo", "pelas", "pelos", "até", "já"
}

PALAVRAS_POSITIVAS = {
    "avanço", "recorde", "vitória", "vence", "conquista", "melhora", "alta",
    "lucro", "aprova", "sucesso", "acordo", "alívio", "crescimento", "oportunidade",
    "recupera", "destaque", "premiação", "premiado", "celebrado", "celebra"
}

PALAVRAS_NEGATIVAS = {
    "crise", "morte", "mortes", "morre", "acidente", "queda", "fraude", "golpe",
    "prisão", "preso", "condena", "alerta", "risco", "ameaça", "falha", "erro",
    "prejuízo", "inflação", "dívida", "violência", "ataque", "tragédia", "desastre",
    "protesto", "greve", "suspenso", "cancela", "bloqueio", "investigação", "crime"
}

def extrair_imagem(item):
    # 1. Tenta mídia padrão do RSS (media_content / media_thumbnail)
    for campo in ("media_content", "media_thumbnail"):
        lista = item.get(campo)
        if lista and isinstance(lista, list) and lista[0].get("url"):
            return lista[0]["url"]

    # 2. Tenta enclosures
    enclosures = item.get("enclosures") or []
    for enc in enclosures:
        url = enc.get("url", "")
        tipo = enc.get("type", "")
        if "image" in tipo or url.lower().endswith((".jpg", ".jpeg", ".png", ".webp")):
            return url

    # 3. Procura <img src="..."> dentro do summary/description
    html_bloco = item.get("summary", "") or item.get("description", "")
    match = re.search(r'<img[^>]+src=["\']([^"\']+)["\']', html_bloco, flags=re.IGNORECASE)
    if match:
        return match.group(1)

    return ""

def classificar_tom(titulo):
    tokens = re.findall(r'\b[a-zA-ZÀ-ÿ]+\b', titulo.lower())
    score_pos = sum(1 for t in tokens if t in PALAVRAS_POSITIVAS)
    score_neg = sum(1 for t in tokens if t in PALAVRAS_NEGATIVAS)

    if score_neg > score_pos:
        return "Negativo"
    if score_pos > score_neg:
        return "Positivo"
    return "Neutro"

def coletar_dados():
    print("A recolher notícias atualizadas do G1...")
    agora = datetime.now()
    limite_24h = agora - timedelta(hours=24)

    noticias_24h = []
    noticias_todas = []
    contagem_categorias_24h = {cat: 0 for cat in FEEDS.keys()}
    contagem_sentimentos = {"Positivo": 0, "Neutro": 0, "Negativo": 0}
    todas_palavras = []

    for editoria, url in FEEDS.items():
        feed = feedparser.parse(url)

        for item in feed.entries:
            titulo = item.get("title", "").strip()
            link = item.get("link", "").strip()
            if not titulo or not link:
                continue

            publicado = item.get("published_parsed")
            if publicado:
                dt = datetime(*publicado[:6])
            else:
                dt = agora

            dentro_24h = dt >= limite_24h
            tom = classificar_tom(titulo)
            imagem = extrair_imagem(item)

            registro = {
                "editoria": editoria,
                "titulo": titulo,
                "link": link,
                "imagem": imagem,
                "data_iso": dt.strftime("%Y-%m-%d %H:%M"),
                "horario": dt.strftime("%H:%M"),
                "data_curta": dt.strftime("%d/%m %H:%M"),
                "tom": tom,
                "ultimas_24h": dentro_24h
            }

            noticias_todas.append(registro)

            if dentro_24h:
                noticias_24h.append(registro)
                contagem_categorias_24h[editoria] += 1
                contagem_sentimentos[tom] += 1

                palavras = re.findall(r'\b[a-zA-ZÀ-ÿ]{4,}\b', titulo.lower())
                todas_palavras.extend([p for p in palavras if p not in STOPWORDS])

    # Se houver poucas notícias marcadas nas últimas 24h por diferença de fuso, usa as mais recentes como apoio
    base_analise = noticias_24h if noticias_24h else noticias_todas
    if not noticias_24h:
        for cat in FEEDS.keys():
            contagem_categorias_24h[cat] = sum(1 for n in noticias_todas if n["editoria"] == cat)
        for n in noticias_todas:
            contagem_sentimentos[n["tom"]] += 1
            palavras = re.findall(r'\b[a-zA-ZÀ-ÿ]{4,}\b', n["titulo"].lower())
            todas_palavras.extend([p for p in palavras if p not in STOPWORDS])

    editoria_mais_quente = max(contagem_categorias_24h, key=contagem_categorias_24h.get)
    top_palavra_tupla = Counter(todas_palavras).most_common(1)
    palavra_destaque = top_palavra_tupla[0][0].capitalize() if top_palavra_tupla else "-"

    # Ordena do mais recente para o mais antigo
    base_analise.sort(key=lambda x: x["data_iso"], reverse=True)

    payload = {
        "ultima_atualizacao_python": agora.strftime("%d/%m/%Y às %H:%M:%S"),
        "total_24h": len(noticias_24h) if noticias_24h else len(noticias_todas),
        "editoria_mais_quente": editoria_mais_quente,
        "palavra_destaque": palavra_destaque,
        "por_categoria": contagem_categorias_24h,
        "sentimentos": contagem_sentimentos,
        "manchetes": base_analise[:80]
    }

    with open("dados_g1.js", "w", encoding="utf-8") as f:
        f.write(f"const DADOS_G1 = {json.dumps(payload, ensure_ascii=False, indent=2)};")

    print(f"Sucesso! {len(payload['manchetes'])} manchetes guardadas em 'dados_g1.js'.")

if __name__ == "__main__":
    coletar_dados()