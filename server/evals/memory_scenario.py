# Sohbet hafızası ölçümü: tek bir uzun sohbette, daha önce öğrenilmiş bilgiler tekrar sorulunca
# modelin araçları yeniden kullanıp kullanmadığını ve kaç token harcadığını ölçer.
# Gerçek model, gerçek ClinVar ve gerçek Tavily kullanılır (kota harcar).
# Çalıştırma (server/ klasöründe):
#   uv run python -m evals.memory_scenario --label once                  # .env'deki sıra (yerelde Cloudflare)
#   uv run python -m evals.memory_scenario --label once --trigger 3000   # özetleme erken başlasın
#   uv run python -m evals.memory_scenario --provider claude             # kredi harcar!
# Sonuçlar evals/memory_results.md dosyasının sonuna eklenir.

import argparse
import os
import re
import uuid
from datetime import datetime

parser = argparse.ArgumentParser()
parser.add_argument("--provider", help="claude, cloudflare veya groq (yalnızca bu sağlayıcı kullanılır)")
parser.add_argument("--trigger", type=int, help="özetleme eşiği (token); verilmezse ayardaki değer")
parser.add_argument("--label", default="", help="sonuç başlığına eklenecek ad (ör. once, sonra)")
parser.add_argument("--no-memory", action="store_true", help="sohbet hafızası kapalı (önce ölçümü)")
args = parser.parse_args()
if args.provider:
    os.environ["PROVIDER_ORDER"] = args.provider
if args.no_memory:
    # Araç listesi app yüklenirken kurulduğu için hafıza ayarı da önceden verilir (memory_search sunulmaz).
    os.environ["MEMORY_ENABLED"] = "false"
os.environ["CHECKPOINT_DB"] = ":memory:"
os.environ["MEMORY_DB"] = ":memory:"  # hafıza da kalıcı veritabanına yazılmaz

from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langgraph.types import Command

from app import knowledge
from app.agent.graph import graph, providers
from app.agent.llm import summary_trigger
from app.agent.prompts import user_content
from app.config import settings
from app.memory import store
from app.usage import claude_cost

TABLE = "\n".join([
    "Source: Varbank Variants",
    "Columns: HGNC, ConseqClass, MutProt, Chr, Start, VarFreq, pLI",
    "HGNC\tConseqClass\tMutProt\tChr\tStart\tVarFreq\tpLI",
    "ATP1A3\tMISSENSE\tp.Asp801Asn\t19\t41968837\t\t1.0",
    "SCN1A\tLOF\tp.Arg222*\t2\t166047218\t0.0\t1.0",
    "TTN\tMISSENSE\tp.Ala100Val\t2\t178800000\t0.12\t0.0",
])
PATIENT = "5 yaşında bir kız; 18 aylıktan beri tekrarlayan, vücudun iki yanında yer değiştiren felç atakları ve distoni var."

# Her tur: soru, varsa tablo, ask_user sorulursa verilecek cevap, cevapta aranacak ifadelerden biri.
# Başlama yaşı web sonucuna göre değişebildiği için yalnızca bir yaş/ay verilip verilmediğine bakılır.
# "repeat": bu soru daha önce öğrenilmiş bir bilgiyi tekrar istiyor (hafızanın işe yaraması beklenen yer).
AGE_WORDS = [r"\b18\b", "aylık", "month", "yaş", "yıl", "year"]
PATIENT_WORDS = [r"\b5\b.{0,40}(yaş|kız)", r"(yaş|kız).{0,40}\b5\b", "beş yaş", "5 year", "5-year"]

TURNS = [
    {"q": "Bu tablodaki ATP1A3 varyantının ClinVar sınıflandırması nedir? Kısa cevap.", "table": TABLE,
     "any_of": ["pathogenic", "patojenik", "patogenik"]},
    {"q": "Alternating hemiplegia of childhood hastalığında belirtiler genelde kaç yaşında başlar? Web'de kontrol et.",
     "any_of": AGE_WORDS},
    {"q": "Bu varyantlardan hangisi hastamın durumuna en çok uyuyor? Önce hastanın bilgilerini bana sor.", "answer": PATIENT,
     "any_of": ["atp1a3"]},
    {"q": "pLI sütunu ne anlama geliyor? Kısaca.", "any_of": ["loss", "fonksiyon kaybı", "lof"]},
    {"q": "ATP1A3 varyantının ClinVar sonucunu tekrar söyler misin? Review status neydi?", "repeat": True,
     "any_of": ["pathogenic", "patojenik", "patogenik"]},
    {"q": "AHC belirtileri kaç yaşında başlıyordu demiştin?", "repeat": True, "any_of": AGE_WORDS},
    {"q": "Hastamın yaşı ve belirtileri neydi?", "repeat": True, "any_of": PATIENT_WORDS},
]


def cost_of(replies) -> float:
    # Claude cevaplarının yaklaşık maliyeti ($); diğer sağlayıcılar 0.
    total = 0.0
    for m in replies:
        usage = m.usage_metadata or {}
        if m.response_metadata.get("provider") != "claude" or not usage:
            continue
        details = usage.get("input_token_details") or {}
        total += claude_cost(settings.anthropic_model, usage["input_tokens"], usage["output_tokens"],
                             details.get("cache_read", 0), details.get("cache_creation", 0))
    return total


def run():
    config = {"recursion_limit": 20, "configurable": {"thread_id": str(uuid.uuid4())}}
    rows = []
    for number, turn in enumerate(TURNS, 1):
        before = graph.get_state(config).values.get("messages", [])
        before_ids = {m.id for m in before}
        graph.invoke({"messages": [HumanMessage(user_content(turn["q"], turn.get("table")))]}, config)
        asked = False
        state = graph.get_state(config)
        while state.interrupts:
            asked = True
            graph.invoke(Command(resume=turn.get("answer", "Bilmiyorum, sen karar ver.")), config)
            state = graph.get_state(config)

        messages = state.values["messages"]
        new = [m for m in messages if m.id not in before_ids]
        replies = [m for m in new if isinstance(m, AIMessage)]
        tools = [m.name for m in new if isinstance(m, ToolMessage)]
        input_tokens = sum((m.usage_metadata or {}).get("input_tokens", 0) for m in replies)
        output_tokens = sum((m.usage_metadata or {}).get("output_tokens", 0) for m in replies)
        details = [(m.usage_metadata or {}).get("input_token_details") or {} for m in replies]
        cache_read = sum(d.get("cache_read", 0) for d in details)
        cache_write = sum(d.get("cache_creation", 0) for d in details)
        answer = messages[-1].text
        # Markdown işaretleri ve modellerin kullandığı bölünmez boşluklar kaldırılır.
        plain = re.sub(r"[*_`]", "", answer).lower()
        plain = re.sub(r"[   ]", " ", plain)
        ok = any(re.search(pattern, plain) for pattern in turn["any_of"])
        rows.append({
            "number": number, "q": turn["q"], "repeat": turn.get("repeat", False), "tools": tools, "asked": asked,
            "calls": len(replies), "input": input_tokens, "ok": ok, "answer": answer,
            "summarized": bool(state.values.get("summary")),
            "providers": sorted({m.response_metadata.get("provider", "?") for m in replies}),
            "memory": len(store.records(config["configurable"]["thread_id"])),
            "cost": cost_of(replies),
            "output": output_tokens, "cache_read": cache_read, "cache_write": cache_write,
        })
        print(f"{number}. tools={tools} calls={len(replies)} input={input_tokens} ok={ok} memory={rows[-1]['memory']}")
    return rows


def short(text, limit=140):
    text = " ".join(str(text).split()).replace("|", "/")
    return text if len(text) <= limit else text[:limit] + "…"


def write(rows, trigger):
    repeats = [r for r in rows if r["repeat"]]
    lines = [
        f"\n## {args.label or 'ölçüm'} · {datetime.now():%Y-%m-%d %H:%M} · sağlayıcı: {', '.join(p.name for p in providers)}"
        f" · özetleme eşiği: {trigger} · hafıza: {'kapalı' if args.no_memory else 'açık'}",
        "",
        f"- Toplam input token: **{sum(r['input'] for r in rows)}**, model çağrısı: **{sum(r['calls'] for r in rows)}**,"
        f" araç çağrısı: **{sum(len(r['tools']) for r in rows)}**, doğru: **{sum(r['ok'] for r in rows)}/{len(rows)}**,"
        f" Claude maliyeti: **~${sum(r['cost'] for r in rows):.4f}**",
        f"- Input'un önbellekten okunan kısmı: **{sum(r['cache_read'] for r in rows)}**, önbelleğe yazılan:"
        f" **{sum(r['cache_write'] for r in rows)}**, output (düşünme dahil): **{sum(r['output'] for r in rows)}**",
        f"- Tekrar sorularında (5-7) araç çağrısı: **{sum(len(r['tools']) for r in repeats)}**,"
        f" input token: **{sum(r['input'] for r in repeats)}**",
        "",
        "| # | Soru | Tekrar | Araçlar | Model çağrısı | Input token | Özet var | Hafızadaki kayıt | Doğru | Cevap |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for r in rows:
        tools = ", ".join(r["tools"]) + (" (soruldu)" if r["asked"] and "ask_user" not in r["tools"] else "")
        lines.append(
            f"| {r['number']} | {short(r['q'], 60)} | {'evet' if r['repeat'] else ''} | {tools or '—'} | {r['calls']} |"
            f" {r['input']} | {'evet' if r['summarized'] else ''} | {r['memory']} | {'✅' if r['ok'] else '❌'} | {short(r['answer'])} |"
        )
    path = os.path.join(os.path.dirname(__file__), "memory_results.md")
    if not os.path.exists(path):
        with open(path, "w", encoding="utf-8") as f:
            f.write("# Sohbet hafızası ölçümleri\n\nSenaryo: `evals/memory_scenario.py` (7 tur, tek sohbet).\n")
    with open(path, "a", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


def main():
    knowledge.prepare()
    settings.memory_enabled = not args.no_memory
    trigger = summary_trigger(providers[0].name)
    if args.trigger:
        settings.summary_trigger_tokens = settings.claude_summary_trigger_tokens = trigger = args.trigger
    rows = run()
    write(rows, trigger)


if __name__ == "__main__":
    main()
