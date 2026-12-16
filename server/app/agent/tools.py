# Agent'ın kullanabileceği araçlar: web araması (Tavily), ClinVar sorgusu, Varbank rehberinde arama (RAG)
# ve kullanıcıya soru sorma.

from langchain_core.runnables import RunnableConfig
from langchain_core.tools import tool
from langgraph.types import interrupt
from tavily import TavilyClient

from app import knowledge
from app.agent import clinvar
from app.agent.prompts import WEB_CLOSE, WEB_OPEN
from app.config import settings
from app.memory import lookup as memory_lookup

MAX_RESULTS = 3
MAX_CONTENT_CHARS = 700
MAX_QUERY_CHARS = 200
SEARCH_TIMEOUT_SECONDS = 15
MAX_QUESTION_CHARS = 300
MAX_OPTIONS = 4
MAX_OPTION_CHARS = 80

tavily = TavilyClient(api_key=settings.tavily_api_key.get_secret_value())


# Docstring (""" """ içindeki metin) modele aracın açıklaması olarak gönderilir.
# Model aracı ne zaman ve nasıl kullanacağına bu metne bakarak karar verir.
@tool(response_format="content_and_artifact")
def web_search(query: str, config: RunnableConfig = None):
    """Search the web for information that is not in the user's data, such as what a gene,
    variant, disease or term means, or recent literature. Use a short keyword query.
    Never copy rows, sample names or identifiers from the user's table into the query."""
    # config: LangGraph'ın verdiği ayarlar (sohbet kimliği burada). Modele gösterilmez.
    remembered = memory_lookup.web_from_memory(config, query[:MAX_QUERY_CHARS])
    if remembered:
        return remembered
    response = tavily.search(query[:MAX_QUERY_CHARS], max_results=MAX_RESULTS, timeout=SEARCH_TIMEOUT_SECONDS)

    texts = []
    sources = []
    for result in response["results"]:
        texts.append(f"Title: {result['title']}\nURL: {result['url']}\n{result['content'][:MAX_CONTENT_CHARS]}")
        if result["url"].startswith(("https://", "http://")):
            sources.append({"title": result["title"], "url": result["url"]})

    text = "\n\n".join(texts).replace(WEB_OPEN, "").replace(WEB_CLOSE, "")
    # İlk değer modele gider, ikincisi (kaynak listesi) yalnızca eklentiye gösterilmek için saklanır.
    return f"{WEB_OPEN}\n{text}\n{WEB_CLOSE}", sources


@tool(response_format="content_and_artifact")
def clinvar_lookup(gene: str = "", protein_change: str = "", chromosome: str = "", position: str = "", clinvar_id: str = "",
                   config: RunnableConfig = None):
    """Look up the current ClinVar classification of a variant (pathogenic, benign, uncertain, review status,
    conditions). Give the gene symbol and the protein change in HGVS form (e.g. gene="ATP1A3",
    protein_change="p.Val333Asp"); add the GRCh38 chromosome and position (Varbank's Chr and Start columns)
    when available; or give a ClinVar ID from the VarInfo column (e.g. clinvar_id="128304").
    Use this instead of web_search for ClinVar questions. Never put patient or sample identifiers in the arguments."""
    args = {"gene": gene, "protein_change": protein_change, "chromosome": chromosome, "position": position,
            "clinvar_id": clinvar_id}
    return memory_lookup.clinvar_from_memory(config, args) or clinvar.lookup(**args)


@tool(response_format="content_and_artifact")
def varbank_docs_search(query: str):
    """Search the Varbank 2.0 guide (based on Varbank's own help texts) for what a Varbank column, filter,
    genetic model, page or genotype field means, e.g. query="caller letters in CI field" or
    "InhouseDB filter". Write a short English query. Use it for Varbank-specific details that the short
    column guide in your instructions does not cover; do not use web_search for these."""
    results = knowledge.search(query[:MAX_QUERY_CHARS])
    if results is None:
        return "The Varbank guide is not available right now. Answer from the short column guide and say so.", []
    if not results:
        return "The Varbank guide has no section about this. Do not guess Varbank-specific details.", []
    text = "\n\n".join(f"Section: {r['heading']}\n{r['text']}" for r in results)
    # Panelde kaynak olarak bölüm başlıkları gösterilir (bağlantısı yok).
    sources = [{"title": f"Varbank guide: {r['heading']}"} for r in results]
    return text, sources


@tool(response_format="content_and_artifact")
def memory_search(query: str, config: RunnableConfig = None):
    """Search what was already found earlier in THIS conversation (ClinVar lookups and web search results),
    when the user refers back to it and it is not in the conversation memory block or the recent messages,
    e.g. query="age of onset of alternating hemiplegia". Write a short English query. Use it before
    web_search for things that may have been looked up earlier in this conversation."""
    return memory_lookup.search_memory(config, query[:MAX_QUERY_CHARS])


@tool
def ask_user(question: str, options: list[str] | None = None):
    """Ask the user a short clarifying question when the request is ambiguous and the right
    answer depends on information only the user knows (for example which disease, phenotype
    or rows they mean). Do not ask about things that are in the data or that you can look up.
    Optionally give 2-4 short answer options."""
    options = [o[:MAX_OPTION_CHARS] for o in (options or [])][:MAX_OPTIONS]

    # interrupt: grafiği burada durdurur ve soruyu dışarı verir.
    # Kullanıcı cevap verince grafik bu satırdan devam eder; interrupt cevabı döndürür.
    answer = interrupt({"question": question[:MAX_QUESTION_CHARS], "options": options})

    return f"The user answered: {answer}"
