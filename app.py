import re
import pandas as pd
import streamlit as st

st.set_page_config(page_title="SA Racing Formgrids Model v16", page_icon="🏇", layout="wide")

st.title("🏇 SA Racing Formgrids Analyzer (v16)")
st.caption("Calibrated for Formgrids (% desc | 3 months | Immediate + subsequent | Wins & 2nds)")

if "paste_box_v16" not in st.session_state:
    st.session_state["paste_box_v16"] = ""

with st.sidebar:
    st.header("⚙️ Model Weights (v16)")
    w_formline = st.slider("Formline Winners Weight", 1.0, 5.0, 2.8, 0.1)
    w_lbh = st.slider("Avg LBH Penalty", 0.1, 2.5, 0.95, 0.05)
    w_pos_gain = st.slider("Positional Gain Bonus", 0.0, 3.0, 1.2, 0.1)
    w_rating = st.slider("Merit/Speed Rating Weight", 0.0, 1.5, 0.35, 0.05)
    st.markdown("---")
    st.markdown("**Formgrids Setup:**\n- Formlines: `% (descending)`\n- Period: `3 months`\n- Runs: `Immediate plus subsequent`\n- Places: `Wins & 2nds`")

MONTHS = {"JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"}
SCRATCHED_PATTERN = re.compile(r"\b(?:Scratched|SCR|Scr\.|Withdrawn|W/D)\b", re.IGNORECASE)

def parse_formgrids_text(raw_text):
    lines = [line.strip() for line in raw_text.splitlines() if line.strip()]
    runners = []
    scratched_list = []
    current_runner = None

    runner_header_pattern = re.compile(
        r"^(\d{1,2})\s+([A-Z][A-Z0-9'\-\s\.]{1,28}?)(?=\s+(?:[A-Z]\s+\d{2,3}\b|\d{2,3}\s+\d{1,2}\s+[mfcg]\b|\d{2}\.\d\b|\())"
    )
    weight_draw_pattern = re.compile(r"\b(\d{2}\.\d)\s+(\d{1,2})\b")
    mr_age_pattern = re.compile(r"\b(\d{2,3})\s+\d{1,2}\s+[mfcg]\b")
    pct_pattern = re.compile(r"(\d{1,3}(?:\.\d+)?)\s*%")
    dist_pattern = re.compile(r"\b(800|1000|1100|1160|1200|1400|1450|1500|1600|1700|1800|1900|2000|2200|2400|2600|2800|3000|3200)\b")
    run_metrics_pattern = re.compile(
        r"\b(\d{1,2})\s+\d{1,2}\.\d\s+(\d{1,2})\s+\d{1,2}\.\d\s+(\d{1,2})\s+(-?\d{1,2}\.\d{2})\b"
    )
    lbh_only_pattern = re.compile(r"(?<!\d)(-?\d{1,2}\.\d{2})(?!\d)")

    for line in lines:
        if re.match(r"^\d{1,2}\s+(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\b", line, re.IGNORECASE):
            header_match = None
        else:
            header_match = runner_header_pattern.match(line)

        if header_match:
            candidate_name = header_match.group(2).strip()
            if candidate_name.upper() not in MONTHS:
                if current_runner:
                    if current_runner.get("Scratched", False):
                        scratched_list.append(f"#{current_runner['No']} {current_runner['Horse']}")
                    else:
                        runners.append(current_runner)

                no = int(header_match.group(1))
                rest_of_line = line[header_match.end():]
                is_scratched = bool(SCRATCHED_PATTERN.search(line))

                mr_match = mr_age_pattern.search(rest_of_line)
                mr = int(mr_match.group(1)) if mr_match else 75

                wd_match = weight_draw_pattern.search(rest_of_line)
                weight = float(wd_match.group(1)) if wd_match else 55.0
                draw = int(wd_match.group(2)) if wd_match and 1 <= int(wd_match.group(2)) <= 24 else 0

                current_runner = {
                    "No": no,
                    "Horse": candidate_name,
                    "Draw": draw,
                    "Weight": weight,
                    "MR": mr,
                    "Scratched": is_scratched,
                    "Header_Lines_Checked": 0,
                    "Formline_Pcts": [float(x) for x in pct_pattern.findall(line)],
                    "Adj_LBHs": [],
                    "Pos_Gains": [],
                    "Raw_Lines": [line]
                }
                continue

        if current_runner:
            current_runner["Raw_Lines"].append(line)
            if SCRATCHED_PATTERN.search(line):
                current_runner["Scratched"] = True

            if current_runner["Draw"] == 0 and current_runner["Header_Lines_Checked"] < 2:
                current_runner["Header_Lines_Checked"] += 1
                wd_wrapped = weight_draw_pattern.search(line)
                if wd_wrapped and 1 <= int(wd_wrapped.group(2)) <= 24:
                    current_runner["Weight"] = float(wd_wrapped.group(1))
                    current_runner["Draw"] = int(wd_wrapped.group(2))
                mr_wrapped = mr_age_pattern.search(line)
                if mr_wrapped:
                    current_runner["MR"] = int(mr_wrapped.group(1))

            pcts = [float(x) for x in pct_pattern.findall(line)]
            if pcts:
                current_runner["Formline_Pcts"].extend(pcts)

            dist_match = dist_pattern.search(line)
            dist = int(dist_match.group(1)) if dist_match else 1200
            dist_factor = 1200.0 / max(dist, 800)

            metrics_match = run_metrics_pattern.search(line)
            if metrics_match:
                pos_800 = int(metrics_match.group(1))
                pos_400 = int(metrics_match.group(2))
                fin_pos = int(metrics_match.group(3))
                raw_lbh = max(0.0, float(metrics_match.group(4)))

                if 1 <= pos_800 <= 20 and 1 <= fin_pos <= 20:
                    current_runner["Pos_Gains"].append(pos_800 - fin_pos)
                elif 1 <= pos_400 <= 20 and 1 <= fin_pos <= 20:
                    current_runner["Pos_Gains"].append(pos_400 - fin_pos)

                if 0.0 <= raw_lbh <= 25.0:
                    current_runner["Adj_LBHs"].append(raw_lbh * dist_factor)
            else:
                lbh_vals = [max(0.0, float(x)) for x in lbh_only_pattern.findall(line)]
                valid_lbhs = [v for v in lbh_vals if 0.0 <= v <= 25.0]
                if valid_lbhs:
                    current_runner["Adj_LBHs"].append(valid_lbhs[0] * dist_factor)

    if current_runner:
        if current_runner.get("Scratched", False):
            scratched_list.append(f"#{current_runner['No']} {current_runner['Horse']}")
        else:
            runners.append(current_runner)

    return runners, scratched_list

def score_runners(runners):
    scored = []
    for r in runners:
        pcts = r["Formline_Pcts"][:4]
        avg_formline = sum(pcts) / len(pcts) if pcts else 0.0

        lbhs = r["Adj_LBHs"][:4]
        avg_lbh = sum(lbhs) / len(lbhs) if lbhs else 6.5

        gains = r["Pos_Gains"][:4]
        avg_gain = sum(gains) / len(gains) if gains else 0.0

        mr = float(r["MR"]) if r["MR"] else 75.0
        draw_bonus = 1.2 if 1 <= r["Draw"] <= 5 else (-0.8 if r["Draw"] >= 12 else 0.0)

        raw_score = (
            (avg_formline * w_formline)
            - (avg_lbh * w_lbh * 5.0)
            + (avg_gain * w_pos_gain * 2.5)
            + ((mr - 70.0) * w_rating)
            + draw_bonus
        )

        badge = ""
        if avg_formline >= 18.0 and avg_lbh <= 3.5:
            badge = "🔥 Top Contender"
        elif avg_formline >= 15.0 and avg_gain >= 2.0:
            badge = "💎 Value / Roughie"
        elif avg_gain >= 3.5:
            badge = "⚡ Late Finisher"

        scored.append({
            "No": r["No"],
            "Horse": r["Horse"],
            "Draw": r["Draw"],
            "Formline %": round(avg_formline, 1),
            "Adj LBH": round(avg_lbh, 2),
            "Pos Gain": round(avg_gain, 1),
            "MR": int(mr),
            "Score": round(raw_score, 2),
            "Alert": badge
        })

    df = pd.DataFrame(scored)
    if not df.empty:
        df = df.sort_values(by="Score", ascending=False).reset_index(drop=True)
        df.index = df.index + 1
    return df

col1, col2 = st.columns([3, 1])
with col1:
    analyze_clicked = st.button("🚀 Analyze Race Card (v16)", type="primary", use_container_width=True)
with col2:
    if st.button("🗑️ Clear Box", use_container_width=True):
        st.session_state["paste_box_v16"] = ""
        st.rerun()

pasted_data = st.text_area(
    "Tap & hold inside box -> Paste Formgrids race text (captures positional gains & Formline %):",
    key="paste_box_v16",
    height=200
)

if analyze_clicked:
    if not pasted_data.strip():
        st.error("Paste your copied Formgrids text first.")
    else:
        parsed_runners, scratched_runners = parse_formgrids_text(pasted_data)
        if not parsed_runners:
            st.warning("Could not detect any runners. Make sure the copied text includes runner numbers, horse names, and weights.")
        else:
            results_df = score_runners(parsed_runners)
            st.success(f"Analyzed {len(results_df)} active runners successfully!")
            if scratched_runners:
                st.caption(f"🚫 Hidden scratched runners: {', '.join(scratched_runners)}")

            top_picks = results_df.head(4)
            st.subheader("🏆 Top 4 Selections")
            pick_cols = st.columns(len(top_picks))
            for idx, (_, row) in enumerate(top_picks.iterrows()):
                with pick_cols[idx]:
                    st.metric(
                        label=f"#{idx + 1}: ({int(row['No'])}) {row['Horse']}",
                        value=f"{row['Score']} pts",
                        delta=row["Alert"] if row["Alert"] else f"Draw {int(row['Draw'])} | Formline {row['Formline %']}%"
                    )

            st.subheader("📊 Full Race Ranking")
            st.dataframe(results_df, use_container_width=True)
