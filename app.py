import re
import pandas as pd
import streamlit as st

st.set_page_config(page_title="SA Formgrids + Strong Finish (v14)", layout="wide")
st.title("🇿🇦 SA Multi-Race Formline & Strong Finish (v14)")


def clean_horse_name(raw_name: str) -> str:
    name = re.sub(r"\([A-Z]{2,4}\)", "", raw_name).replace("*", "")
    return re.sub(r"\s+", " ", name).strip().upper()


def extract_margins_from_prev_runs(prev_str: str) -> list:
    # Extract decimal LBH margins like 1.10, 5.30, 15.90 from glued string "PU15.9013.5018.503.352.853.95"
    nums = re.findall(r"\d{1,2}\.\d{2}", prev_str)
    margins = [float(x) for x in nums if 0.0 <= float(x) <= 50.0]
    # Formgrids orders oldest -> newest left-to-right; reverse so index 0 is the most recent run
    return list(reversed(margins))


def parse_formgrids_v14(raw_text: str) -> pd.DataFrame:
    lines = [line.strip() for line in raw_text.splitlines() if line.strip()]
    races = {}
    current_race = None
    race_counter = 0
    last_horse_no = 0

    for i, line in enumerate(lines):
        upper = line.upper().strip()

        # Detect a new race block via "Time: 12:10" or explicit "Race 4"
        if re.match(r"^TIME:\s*\d{1,2}:\d{2}", upper):
            race_counter += 1
            current_race = race_counter
            last_horse_no = 0
            continue

        m_race = re.match(r"^(?:RACE|R)\s*:?\s*(\d{1,2})\b", upper)
        if m_race and 1 <= int(m_race.group(1)) <= 12 and len(upper) <= 25:
            current_race = int(m_race.group(1))
            race_counter = max(race_counter, current_race)
            last_horse_no = 0
            continue

        # Exact match for Formgrids mobile/desktop row:
        # [PrevRuns] \t [No] \t+ [HORSE NAME] \t [Days] \t Bet note ...
        m_row = re.search(
            r"^(.*?)\t+(\d{1,2})\t+([A-Z][A-Z\s\'\-\*\(\)]{2,32}?)\t+(\d{1,3}|First timer)\t+Bet note",
            line,
            re.IGNORECASE,
        )
        if not m_row:
            # Fallback if tabs were converted to spaces when pasting
            m_row = re.search(
                r"^(.*?)\s+(\d{1,2})\s+([A-Z][A-Z\s\'\-\*\(\)]{2,32}?)\s+(\d{1,3}|First timer)\s+Bet note",
                line,
            )

        if m_row:
            prev_runs_raw = m_row.group(1).strip()
            h_no = int(m_row.group(2))
            h_name = clean_horse_name(m_row.group(3))

            if 1 <= h_no <= 24 and len(h_name) >= 3:
                if current_race is None:
                    race_counter = 1
                    current_race = 1
                elif h_no <= last_horse_no and last_horse_no >= 3:
                    # Horse number reset (e.g. #12 -> #1) marks the start of the next race
                    race_counter += 1
                    current_race = race_counter

                last_horse_no = h_no
                margins = extract_margins_from_prev_runs(prev_runs_raw)
                close_fin = sum(1 for m in margins if m <= 1.50)

                # Extract Trainer & Jockey from the end of the tab-separated row if available
                parts = [p.strip() for p in line.split("\t") if p.strip()]
                jockey = parts[-1] if len(parts) >= 2 else ""
                trainer = parts[-2] if len(parts) >= 3 else ""

                key = (current_race, h_no)
                races[key] = {
                    "Race": current_race,
                    "No": h_no,
                    "Horse": h_name,
                    "Margins": margins,
                    "Close_Finishes": close_fin,
                    "Formline_Winners": 0,
                    "Formline_Placers": 0,
                    "Jockey": jockey,
                    "Trainer": trainer,
                }

    # PASS 2: Scan Formlines section (if pasted below the Racecard) for collateral winners/placers
    current_key = None
    for line in lines:
        upper_line = clean_horse_name(line)
        for key, data in races.items():
            if re.search(rf"(?:^|[·•\-\*]|\b{data['No']})\s*{re.escape(data['Horse'])}\b", upper_line) and "BET NOTE" not in upper_line:
                current_key = key
                break

        fl_row = re.match(
            r"^[·•\-\*]?\s*([A-Z][A-Z\s\'\-\*\(\)]{2,30}?)\s+(\d+)\s+([A-Z][A-Z\s\'\-\*\(\)]{2,30}?)\s+(\d+)\s+(-?\d{1,2}\.\d{2})\b",
            upper_line,
        )
        if fl_row and current_key in races:
            wins = int(fl_row.group(2))
            fin_pos = int(fl_row.group(4))
            races[current_key]["Formline_Winners"] += wins
            if fin_pos in (2, 3):
                races[current_key]["Formline_Placers"] += 1

    return pd.DataFrame(list(races.values()))


def score_runners_v14(df: pd.DataFrame) -> pd.DataFrame:
    if df.empty:
        return df

    # Use last 4 runs for Avg_LBH so one bad historical run doesn't distort current form
    df["Avg_LBH"] = df["Margins"].apply(
        lambda m: round(sum(m[:4]) / len(m[:4]), 2) if m else 6.5
    )
    df["Last_Run_LBH"] = df["Margins"].apply(lambda m: m[0] if m else 6.5)

    def calc_strong_finish(row):
        margins = row["Margins"][:5]
        # Improvement: compare average of earlier runs vs most recent run (margins[0])
        improvement = (
            max(0.0, (sum(margins[1:]) / len(margins[1:])) - margins[0])
            if len(margins) >= 2
            else 0.0
        )
        return round((row["Close_Finishes"] * 1.5) + (improvement * 1.4), 2)

    df["Strong_Finish_Pts"] = df.apply(calc_strong_finish, axis=1)
    df["Score"] = (
        12.0
        - (df["Avg_LBH"] * 1.10)
        + (df["Formline_Winners"] * 2.2)
        + (df["Formline_Placers"] * 1.3)
        + df["Strong_Finish_Pts"]
    ).round(2)

    return df.sort_values(
        by=["Race", "Score", "Last_Run_LBH", "Avg_LBH", "No"],
        ascending=[True, False, True, True, True],
    )


st.markdown("**Ready v14:** Tip: On Formgrids, tap **All Cards** to copy all races in one go, then paste below.")
if "paste_box_v14" not in st.session_state:
    st.session_state["paste_box_v14"] = ""

col1, col2 = st.columns([1, 1])
with col1:
    analyze_clicked = st.button("🚀 Analyze Runners", type="primary", use_container_width=True)
with col2:
    if st.button("🗑️ Clear Box", use_container_width=True):
        st.session_state["paste_box_v14"] = ""
        st.rerun()

pasted_data = st.text_area("Tap & hold inside box -> Paste:", key="paste_box_v14", height=200)

if analyze_clicked:
    if not pasted_data.strip():
        st.error("Paste your copied Formgrids text first.")
    else:
        parsed_df = parse_formgrids_v14(pasted_data)
        if parsed_df.empty:
            st.warning("No runners detected. Make sure you copied the Racecard table containing horse names and 'Bet note'.")
        else:
            scored_df = score_runners_v14(parsed_df)
            st.subheader("🎯 Top Selection Per Race")
            top_picks = scored_df.groupby("Race", as_index=False).first()
            st.dataframe(
                top_picks[["Race", "No", "Horse", "Score", "Last_Run_LBH", "Avg_LBH", "Strong_Finish_Pts", "Jockey"]],
                use_container_width=True,
                hide_index=True,
            )

            st.subheader("📋 Full Field Rankings")
            for race_num, group in scored_df.groupby("Race"):
                with st.expander(f"Race {race_num} ({len(group)} runners)", expanded=True):
                    st.dataframe(
                        group[["No", "Horse", "Score", "Last_Run_LBH", "Avg_LBH", "Strong_Finish_Pts", "Formline_Winners", "Jockey"]],
                        use_container_width=True,
                        hide_index=True,
                    )
