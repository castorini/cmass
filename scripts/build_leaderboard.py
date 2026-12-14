#!/usr/bin/env python3
"""Build the leaderboard from pinned, aggregate-only evaluation results."""
from __future__ import annotations

import html
import json
import sys
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "evaluation"))
from prepare_inputs import COUNTS, QREL_COUNTS

PAGE = ROOT / "docs/leaderboard/index.html"
SYSTEM_PAGE = ROOT / "docs/leaderboard/systems/index.html"
SETS = [("bcp", "BrowseComp-Plus (BCP)"), ("trqa", "Total Recall QA (TRQA)"),
        ("dsqa", "DeepSearchQA (DSQA)"), ("hotpotqa", "HotpotQA")]
MODELS = {
    "sol": ("GPT-6.1 Sol", "https://developers.openai.com/api/docs/models/gpt-6.1-sol", "OpenAI", "API", "high reasoning effort"),
    "gemma": ("Gemma 4 31B", "https://huggingface.co/google/gemma-4-31B-it", "Google DeepMind", "open weights", "IT, thinking enabled"),
    "dr-dci-deepseek": ("DeepSeek-V4-Flash", "https://arxiv.org/abs/2606.14885", "", "", "high Claude Code effort"),
    "dr-dci-glm": ("GLM-5.3-Flash", "https://arxiv.org/abs/2606.14885", "", "", "high Claude Code effort"),
    "qwen": ("Qwen 3.5 9B", "https://huggingface.co/Qwen/Qwen3.5-9B", "Qwen", "open weights", "thinking enabled"),
}
# Affiliations identify the system or baseline team, not the model provider.
# Each source links to the paper that lists the team's affiliations.
TEAMS = {
    "Piika": ("University of Waterloo", "https://arxiv.org/abs/2608.20317"),
    "JevGPT": ("KAUST", "https://arxiv.org/abs/2610.18272v2"),
    "RARG++": ("Tencent · IIE-CAS", "https://arxiv.org/abs/2607.24223v2"),
    "DR-DCI": ("UofT · Texas A&M · Waterloo · UCSD · Verdent · NetMind", "https://arxiv.org/abs/2606.14885"),
    "Rank4Gen": ("ECUST · Tencent · UCAS · ISCAS", "https://aclanthology.org/2026.findings-emnlp.942/"),
}
COLS = ["acc", "p_all", "r_all", "hg", "tc", "cb"]
BOLD = {"acc", "p_all", "r_all", "hg", "cb"}


def one_decimal(value: float) -> Decimal:
    return Decimal(str(value)).quantize(Decimal("0.1"), ROUND_HALF_UP)


def jevgpt_results() -> dict:
    return json.loads((ROOT / "evaluation/jevgpt_results.json").read_text())


def rarg_results() -> dict:
    return json.loads((ROOT / "evaluation/rarg_results.json").read_text())


def rank4gen_results() -> dict:
    return json.loads((ROOT / "evaluation/rank4gen_results.json").read_text())


def dr_dci_results() -> dict:
    return json.loads((ROOT / "evaluation/dr_dci_results.json").read_text())


def table() -> dict:
    results = json.loads((ROOT / "evaluation/results.json").read_text())
    hops = json.loads((ROOT / "evaluation/hop_groundedness_results.json").read_text())["results"]
    accuracy = {(r["dataset"], r["model"], r["condition"]): r for r in results["accuracy"]}
    coverage = {(r["dataset"], r["model"]): r["hop_coverage_percent"] for r in hops}
    data = {}
    for r in results["retrieval"]:
        ds, model = r["dataset"], r["model"]
        a, cb = accuracy[ds, model, "piika"], accuracy[ds, model, "closedbook"]
        data.setdefault(ds, []).append(dict(
            system="piika-" + model, model=model, harness="Piika", baseline=True,
            reasoning="high" if model == "sol" else "medium",
            harness_url="https://github.com/castorini/piika", retriever="BM25",
            retriever_note="k₁ = 0.9, b = 0.4", evidence="None", evidence_note="",
            acc=a.get("accuracy_percent", a.get("strict_accuracy_percent")),
            relaxed=a.get("relaxed_accuracy_percent"),
            cb=cb.get("accuracy_percent", cb.get("strict_accuracy_percent")),
            p_all=r["precision_at_all_percent"], r_all=r["recall_at_all_percent"],
            tc=r["mean_tool_calls"], hg=coverage[ds, "gpt" if model == "sol" else model]))
    jev = jevgpt_results()
    if jev["dataset_release"] != results["qrels_release"] or jev["versions"]["dataset-source"] != results["dataset_revision"]:
        raise ValueError("Leaderboard systems must use the same pinned qrels")
    seen = set()
    for r in jev["results"]:
        ds, system = r["dataset"], r["system"]
        if (ds, system) in seen or r["questions"] != COUNTS[ds]:
            raise ValueError("Duplicate or incomplete JevGPT cohort")
        seen.add((ds, system))
        setup = jev["systems"][system]
        if r["independent_accuracy_percent"] is None:
            raise ValueError("Independent accuracy is required for ranking")
        data[ds].append(dict(
            system=system, model="sol", harness="JevGPT", harness_url=jev["code_url"],
            reasoning="high", harness_label=system,
            retriever=setup["retriever"], retriever_note=setup["retriever_note"],
            evidence=setup["evidence_model"], evidence_note="System One evidence", paper=jev["paper_url"],
            acc=r["independent_accuracy_percent"], relaxed=r["independent_relaxed_accuracy_percent"] if ds == "dsqa" else None,
            cb=None, tc=r["mean_tool_calls"], p_all=r["precision_at_all_percent"], r_all=r["recall_at_all_percent"],
            hg=r["hop_groundedness_percent"]))
    if seen != {(ds, system) for ds, _ in SETS for system in jev["systems"]}:
        raise ValueError("Expected every released dataset for each included JevGPT system")
    rarg = rarg_results()
    if rarg["dataset_release"] != results["qrels_release"] or rarg["versions"]["dataset-source"] != results["dataset_revision"]:
        raise ValueError("Leaderboard systems must use the same pinned qrels")
    if rarg["scope"] != ["bcp"] or len(rarg["results"]) != 1:
        raise ValueError("Only the verified RARG++ BCP cohort is included")
    r = rarg["results"][0]
    if r["dataset"] != "bcp" or r["system"] != "RARG++" or r["questions"] != COUNTS["bcp"]:
        raise ValueError("Expected the complete RARG++ BCP cohort")
    if rarg["accuracy_judge"]["graded"] != r["questions"] or r["independent_accuracy_percent"] is None:
        raise ValueError("Independent accuracy is required for ranking")
    data["bcp"].append(dict(
        system="RARG++", model="sol", harness="RARG++", info_anchor="system-rargpp",
        reasoning="high",
        tool_anchor="rarg-tool-usage", acc=r["independent_accuracy_percent"], relaxed=None,
        cb=None, tc=r["mean_tool_calls"], p_all=r["precision_at_all_percent"],
        r_all=r["recall_at_all_percent"], hg=r["hop_groundedness_percent"]))
    rank4 = rank4gen_results()
    if rank4["dataset_release"] != results["qrels_release"] or rank4["versions"]["dataset-source"] != results["dataset_revision"]:
        raise ValueError("Leaderboard systems must use the same pinned qrels")
    if rank4["status"] != "leaderboard_accuracy_verified" or rank4["accuracy_judge"]["status"] != "complete":
        raise ValueError("Independent Rank4Gen accuracy is required for ranking")
    expected_variants = {"gemma-standard", "gemma-index", "qwen-standard", "qwen-index"}
    if set(rank4["systems"]) != expected_variants:
        raise ValueError("Expected the four submitted Rank4Gen variants")
    seen = set()
    for r in rank4["results"]:
        ds, variant = r["dataset"], r["model"]
        if (ds, variant) in seen or r["questions"] != COUNTS[ds] or r["graded"] != COUNTS[ds]:
            raise ValueError("Duplicate, incomplete or ungraded Rank4Gen cohort")
        if r["independent_accuracy_percent"] is None:
            raise ValueError("Independent Rank4Gen accuracy is required for ranking")
        if (r["total_tool_calls"] != r["search_calls"] + r["read_document_calls"] + r["other_calls"]
                or r["mean_tool_calls"] != r["total_tool_calls"] / r["questions"]):
            raise ValueError("Rank4Gen tool counts must reconcile with the question denominator")
        seen.add((ds, variant))
        setup = rank4["systems"][variant]
        data[ds].append(dict(
            system="rank4gen-" + variant, reasoning="medium",
            model=setup["generator"], harness="Piika", team="Rank4Gen",
            harness_label="Piika + Rank4Gen" + (" (index)" if variant.endswith("-index") else ""),
            info_anchor="system-rank4gen-" + variant,
            tool_anchor="rank4gen-" + variant + "-tool-usage",
            acc=r["independent_accuracy_percent"],
            relaxed=r["independent_relaxed_accuracy_percent"] if ds == "dsqa" else None,
            cb=None, tc=r["mean_tool_calls"], p_all=r["precision_at_all_percent"],
            r_all=r["recall_at_all_percent"], hg=r["hop_coverage_percent"]))
    if seen != {(ds, variant) for ds, _ in SETS for variant in expected_variants}:
        raise ValueError("Expected all four datasets for every Rank4Gen variant")
    dr = dr_dci_results()
    if dr["dataset_release"] != results["qrels_release"] or dr["versions"]["dataset-source"] != results["dataset_revision"]:
        raise ValueError("Leaderboard systems must use the same pinned qrels")
    if dr["status"] != "leaderboard_accuracy_verified" or dr["accuracy_judge"]["status"] != "complete":
        raise ValueError("Independent DR-DCI accuracy is required for ranking")
    expected_models = {"deepseek-v4-flash-meituan": "dr-dci-deepseek", "glm-5.3-flash": "dr-dci-glm"}
    if set(dr["systems"]) != set(expected_models):
        raise ValueError("Expected both submitted DR-DCI models")
    seen = set()
    for r in dr["results"]:
        ds, model = r["dataset"], r["model"]
        if (ds, model) in seen or r["questions"] != COUNTS[ds] or r["pending_or_unavailable"]:
            raise ValueError("Duplicate, incomplete or ungraded DR-DCI cohort")
        if r["graded_by_api"] + r["terminal_unanswered"] != COUNTS[ds] or r["independent_accuracy_percent"] is None:
            raise ValueError("Independent DR-DCI accuracy is required for ranking")
        seen.add((ds, model))
        setup = dr["systems"][model]
        data[ds].append(dict(
            system=expected_models[model], model=expected_models[model], harness="DR-DCI",
            reasoning="high", info_anchor=setup["info_anchor"], tool_anchor=setup["tool_anchor"],
            acc=r["independent_accuracy_percent"],
            relaxed=r["independent_relaxed_accuracy_percent"] if ds == "dsqa" else None,
            cb=None, tc=r["mean_tool_calls"], p_all=r["precision_at_all_percent"],
            r_all=r["recall_at_all_percent"], hg=r["hop_groundedness_percent"],
            retrieval_anchor=setup["info_anchor"].removeprefix("system-") + "-retrieval-stages",
            metric_notes={k: "Retrieval set: exported workspace inventory. Definition and coverage limitations open in a new tab."
                          for k in ("p_all", "r_all", "hg")}))
    if seen != {(ds, model) for ds, _ in SETS for model in expected_models}:
        raise ValueError("Expected all four datasets for each DR-DCI model")
    return data


def link(url: str, label: str, *, new_tab: bool = False) -> str:
    attrs = ' target="_blank" rel="noopener" title="Opens in a new tab"' if new_tab else ""
    return f'<a href="{html.escape(url, quote=True)}"{attrs}>{html.escape(label)}</a>'


def rows() -> list[str]:
    data, out = table(), []
    for key, label in SETS:
        ranked = sorted(data[key], key=lambda r: -r["acc"])
        best = {c: max(r[c] for r in ranked if r[c] is not None) for c in BOLD}
        out.append(f'          <tbody data-set="{key}">')
        out.append(f'            <tr class="set-row"><th scope="rowgroup" colspan="9">{label}'
                   f'<span>{COUNTS[key]} questions &middot; {QREL_COUNTS[key]:,} qrels</span></th></tr>')
        previous, rank = None, 0
        for position, r in enumerate(ranked, 1):
            if r["acc"] != previous:
                rank = position
            previous = r["acc"]
            name, url, org, kind, note = MODELS[r["model"]]
            cells = []
            for c in COLS:
                cls = ["num"] + (["key"] if c == "acc" else []) + (["best"] if c in BOLD and r[c] == best[c] else [])
                if r[c] is None:
                    reason = html.escape(r.get("unavailable_notes", {}).get(c, "Not evaluated for this system"), quote=True)
                    value = f'<span aria-label="Unavailable" title="{reason}">—</span>'
                else:
                    value = str(one_decimal(r[c]))
                    if c in r.get("metric_notes", {}):
                        note = html.escape(r["metric_notes"][c], quote=True)
                        value = f'<a href="systems/#{r["retrieval_anchor"]}" target="_blank" rel="noopener" title="{note}">{value}</a>'
                tool_anchor = r.get("tool_anchor", "jev-tool-usage" if r["harness"] == "JevGPT" else None)
                if c == "tc" and tool_anchor:
                    value = f'<a class="tool-detail" href="systems/#{tool_anchor}" target="_blank" rel="noopener" title="Mean total tool calls per question; breakdown opens in a new tab">{value}</a>'
                if c == "acc" and r["relaxed"] is not None:
                    value += f'<span class="cell-sub relaxed">{one_decimal(r["relaxed"])} relaxed</span>'
                cells.append(f'<td class="{" ".join(cls)}">{value}</td>')
            info_url = "systems/#" + r.get("info_anchor", "system-" + r["system"].lower())
            label = f'{name} ({r["reasoning"]}) · {r.get("harness_label", r["harness"])}'
            title = link(info_url, label, new_tab=True)
            if r.get("baseline", False):
                title += '<sup class="baseline-mark" role="img" aria-label="CMASS-team baseline" title="CMASS-team baseline">†</sup>'
            detail = link(info_url, "System info ↗", new_tab=True)
            model = f'<td class="model">{title}<span class="cell-sub">{detail}</span></td>'
            team, source = TEAMS[r.get("team", r["harness"])]
            affiliation = f'<td class="affiliation">{link(source, team, new_tab=True)}</td>'
            out.append(f'            <tr data-system="{r["system"]}"><td class="rank">{rank}</td>{model}{affiliation}{"".join(cells)}</tr>')
        out.append('          </tbody>')
    return out


def tool_rows() -> list[str]:
    data = jevgpt_results()["results"]
    out = []
    for ds, _ in SETS:
        out.append(f'          <tbody data-set="{ds}">')
        for r in data:
            if r["dataset"] != ds:
                continue
            tools = r["tool_calls"]
            values = [ds.upper() if ds != "hotpotqa" else "HotpotQA", r["system"]]
            values += [str(tools.get(t, 0)) for t in ("search", "read_search_results", "jev_find", "read_document")]
            values += [str(one_decimal(r["mean_tool_calls"]))]
            out.append('            <tr>' + ''.join(f'<td>{html.escape(v)}</td>' for v in values) + '</tr>')
        out.append('          </tbody>')
    return out


def rarg_tool_rows() -> list[str]:
    r = rarg_results()["results"][0]
    values = ["BCP", "RARG++"] + [str(r["tool_calls"][t]) for t in ("embed_recall", "bash", "read")]
    values += [str(r["total_tool_calls"]), str(one_decimal(r["mean_tool_calls"]))]
    return ['          <tbody><tr>' + ''.join(f'<td>{html.escape(v)}</td>' for v in values) + '</tr></tbody>']


def rank4gen_tool_rows(variant: str) -> list[str]:
    data = {r["dataset"]: r for r in rank4gen_results()["results"] if r["model"] == variant}
    out = ['          <tbody>']
    for ds, _ in SETS:
        r = data[ds]
        values = [ds.upper() if ds != "hotpotqa" else "HotpotQA", str(r["questions"])]
        values += [str(r[k]) for k in ("search_calls", "read_document_calls", "other_calls", "total_tool_calls")]
        values += [str(one_decimal(r["mean_tool_calls"]))]
        out.append('            <tr>' + ''.join(f'<td>{html.escape(v)}</td>' for v in values) + '</tr>')
    out.append('          </tbody>')
    return out


def main() -> None:
    system_sections = [("jev-tools", tool_rows()), ("rarg-tools", rarg_tool_rows())]
    system_sections += [("rank4gen-" + variant + "-tools", rank4gen_tool_rows(variant))
                        for variant in rank4gen_results()["systems"]]
    for page, sections in [(PAGE, [("rows", rows())]),
                           (SYSTEM_PAGE, system_sections)]:
        text = page.read_text()
        for name, content in sections:
            start, end = f"<!-- {name}:start -->", f"<!-- {name}:end -->"
            i, j = text.index(start) + len(start), text.index(end)
            text = text[:i] + "\n" + "\n".join(content) + "\n          " + text[j:]
        page.write_text(text)


if __name__ == "__main__":
    main()
