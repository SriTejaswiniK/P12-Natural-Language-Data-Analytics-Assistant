from pathlib import Path
from app import build_orchestrator

EVIDENCE_DIR = Path("evidence")
EVIDENCE_DIR.mkdir(exist_ok=True)

scenarios = [
    {
        "filename": "conversation_01.txt",
        "title": "Overall Sales Analysis",
        "queries": ["total sales"]
    },
    {
        "filename": "conversation_02.txt",
        "title": "Sales by Region",
        "queries": ["sales by region"]
    },
    {
        "filename": "conversation_03.txt",
        "title": "Top 5 Sub-Categories by Profit",
        "queries": ["top 5 sub-categories by profit"]
    },
    {
        "filename": "conversation_04.txt",
        "title": "Filter Memory and Reset",
        "queries": ["only West", "total sales", "clear filters"]
    },
    {
        "filename": "conversation_05.txt",
        "title": "Unsafe Request Refusal",
        "queries": ["delete all records"]
    }
]

for scenario in scenarios:
    orchestrator, df = build_orchestrator(session_path=None)

    for query in scenario["queries"]:
        response = orchestrator.handle_turn(query)
        print(
            scenario["filename"],
            "| Query:", query,
            "| Route:", response.route,
            "| Status:", response.result.status
        )

    output = [
        "P12 - Natural-Language Data Analytics Assistant",
        "Scenario: " + scenario["title"],
        "Dataset: data/sample.csv",
        "=" * 65,
        "",
        orchestrator.transcript(),
        "",
        "EXECUTION DETAILS",
        "-" * 65
    ]

    for turn in orchestrator.history:
        output.append(
            f"Turn {turn.turn}: Query={turn.user_text!r} | "
            f"Route={turn.route} | Status={turn.result.status} | "
            f"Reason={turn.result.reason or 'None'}"
        )

    file_path = EVIDENCE_DIR / scenario["filename"]
    file_path.write_text("\n".join(output), encoding="utf-8")

    print("Saved:", file_path)

print("\nAll five conversation transcripts generated.")
