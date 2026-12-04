import re
import pandas as pd
import streamlit as st

st.set_page_config(page_title="SA Formgrids + Strong Finish (v13)", layout="wide")
st.title("🇿🇦 SA Multi-Race Formline & Strong Finish (v13)")


def clean_horse_name(raw_name: str) -> str:
    name = re.sub(r"\([A-Z]{2,4}\)", "", raw_name).replace("*", "")
    return re.sub(r"\s+", " ", name).strip().upper()


def parse_formgrids_v13(raw_text: str) -> pd.DataFrame:
    lines = [line.strip() for line in raw_text.splitlines() if line.strip()]
    races = {}
    current_race = None
    race_counter = 0
    last_horse_no = 0

    blocked_terms = {
        "COMING OUT TO WIN", "COMING OUT TO WIN/2ND", "WINS", "2ND'S",
        "FORM SOURCE", "FIN LBH", "DR WGHT", "MONTHS", "DAYS", "WEEKS",
        "GOING BACK", "RACECARD", "FORMLINES", "RESULTS", "ENTRIES",
        "BET NOTE", "JOCKEY", "TRAINER", "EQUIP", "FIRST TIMER",
        "PREVIOUS RACES", "HORSE", "AGE", "SEX", "SCRATCHED", "SHARE",
        "BUY OUR PROGRAMMERS A COFFEE", "CORPORATE & LEGAL", "DISCLAIMER",
        "PRIVACY POLICY", "COOKIE POLICY", "ALL RIGHTS RESERVED", "LOGIN/REGISTER",
        "FIRST", "SECOND", "THIRD", "FOURTH", "FIFTH", "CARD A", "ALL COUNTRIES",
        "WINNAMANJE", "GRID INFO:", "GRID WIDTH:", "LBH"
    }

    def is_valid_name(name: str) -> bool:
        name = clean_horse_name(name)
        if len(name) < 3 or name in blocked_terms:
            return False
        blocked_substrings = [
            "COMING OUT", "MONTHS", "FORMGRIDS", "COPYRIGHT", "WATCHLIST",
            "HOLLYWOODBETS", "MAIDEN", "HANDICAP", "PLATE", "STAKES",
            "TURF CLUB", "PRIZE", "WORK RIDERS", "METRES", "TURF", "POLYTRACK",
            "GOING:", "PENETROMETER", "FALSE RAIL", "ADVERTISE", "PRIVACY", "COOKIE",
            "NELSON MANDELA", "SOUTH AFRICAN HORSE", "BUY A COFFEE", "HELPSEARCH"
        ]
        if any(t in name for t in blocked_substrings):
            return False
        if re.match(r"^[A-Z]\s+[A-Z]{2,}", name) and len(name.split()) <= 3:
            return False
        return bool(re.search(r"[A-Z]{3,}", name))

    for i, line in enumerate(lines):
        upper = line.upper().strip()

        # Detect new Formgrids mobile race card block via "Time: 12:10"
        if re.match(r"^TIME:\s*\d{1,2}:\d{2}", upper):
            race_counter += 1
            current_race = race_counter
            last_horse_no = 0
            continue

        # Also detect explicit "Race 4" or "R4" headers if present
        m_race = re.match(r"^(?:RACE|R)\s*:?\s*(\d{1,2})\b", upper)
        if m_race and 1 <= int(m_race.group(1)) <= 12 and len(upper) <= 25:
            current_race = int(m_race.group(1))
            race_counter = max(race_counter, current_race)
            last_horse_no = 0
            continue

        h_no = None
        h_name = None

        # Format A: "2 HORSE NAME ..." on one line
        m_same = re.match(r"^(?:form\d+\.\d+\s+)?(\d{1,2})\s+([A-Z][A-Z\s\'\-\*\(\)]{2,32}?)(?=\s+(?:\d{1,3}(?:\.\d)?\b|Bet note|First timer|\(\d+\)|[A-Z][a-z]+)|$)", line)
        if m_same:
            cand_no = int(m_same.group(1))
            cand_name = clean_horse_name(m_same.group(2))
            if 1 <= cand_no <= 24 and is_valid_name(cand_name):
                h_no, h_name = cand_no, cand_name

        # Format B: "2" on one line, "HORSE NAME" on next line
        if h_no is None and re.match(r"^(\d{1,2})$", line) and i + 1 < len(lines):
            cand_no = int(line)
            raw_next = lines[i + 1].strip()
            cand_name = clean_horse_name(raw_next)
            if 1 <= cand_no <= 24 and raw_next.isupper() and is_valid_name(cand_name):
                h_no, h_name = cand_no, cand_name

        # Format C: "2. HORSE NAME" or "2 - HORSE NAME"
        if h_no is None:
            m_dot = re.match(r"^(\d{1,2})[\.\-\)]\s*([A-Z][A-Z\s\'\-\*\(\)]{2,32})$", line)
            if m_dot:
                cand_no = int(m_dot.group(1))
                cand_name = clean_horse_name(m_dot.group(2))
                if 1 <= cand_no <= 24 and is_valid_name(cand_name):
                    h_no, h_name = cand_no, cand_name

        if h_no is not None and h_name is not None:
            if current_race is None:
                race_counter = 1
                current_race = 1
            elif h_no < last_horse_no and last_horse_no >= 4:
                race_counter += 1
                current_race = race_counter

            last_horse_no = h_no
            key = (current_race, h_no)
            if key not in races:
                races[key] = {"Race": current_race, "No": h_no, "Horse": h_name, "Margins": [], "Formline_Winners": 0, "Formline_Placers": 0, "Close_Finishes": 0}

    # PASS 2: Extract Formlines & Margins per Race
    current_race = None
    current_key = None
    race_counter = 0

    for i, line in enumerate(lines):
        upper = line.upper().strip()
        if re.match(r"^TIME:\s*\d{1,2}:\d{2}", upper):
            race_counter += 1
            current_race = race_counter
            current_key = None
            continue

        m_race = re.match(r"^(?:RACE|R)\s*:?\s*(\d{1,2})\b", upper)
        if m_race and 1 <= int(m_race.group(1)) <= 12 and len(upper) <= 25:
            current_race = int(m_race.group(1))
            race_counter = max(race_counter, current_race)
            current_key = None
            continue

        upper_line = clean_horse_name(line)

        for (r_no, h_no), data in races.items():
            if (current_race is None or r_no == current_race) and re.search(rf"(?:^|[·•\-\*]|\b{h_no}[\.\-\)]?)\s*{re.escape(data['Horse'])}\b", upper_line):
                current_race = r_no
                current_key = (r_no, h_no)
                break

        if current_race is None:
            continue

        race_lbh = re.search(r"\b(\d{1,2})\s+([A-Z][A-Z\s\'\-\*\(\)]{2,30}?)\s+(?:[A-Z][a-z]+.*?\s+)?(-?\d{1,2}\.\d{2})\s+\d{2,3}(?:\.\d{1,2})?", line)
        if race_lbh:
            h_no = int(race_lbh.group(1))
            h_name = clean_horse_name(race_lbh.group(2))
            lbh = float(race_lbh.group(3))
            key = (current_race, h_no)
            if key in races and races[key]["Horse"] == h_name:
                clean_m = 0.0 if lbh <= 0 else lbh
                races[key]["Margins"].append(clean_m)
                if clean_m <= 1.50:
                    races[key]["Close_Finishes"] += 1
                current_key = key
            continue

        fl_row = re.match(r"^[·•\-\*]?\s*([A-Z][A-Z\s\'\-\*\(\)]{2,30}?)\s+(\d+)\s+([A-Z][A-Z\s\'\-\*\(\)]{2,30}?)\s+(\d+)\s+(-?\d{1,2}\.\d{2})\b", upper_line)
        if fl_row and current_key in races:
            wins = int(fl_row.group(2))
            fin_pos = int(fl_row.group(4))
            lbh = float(fl_row.group(5))
            clean_m = 0.0 if lbh <= 0 else lbh

            races[current_key]["Formline_Winners"] += wins
            if fin_pos in (2, 3):
                races[current_key]["Formline_Placers"] += 1
            if clean_m <= 1.50:
                races[current_key]["Close_Finishes"] += 1
            races[current_key]["Margins"].append(clean_m)

    return pd.DataFrame(list(races.values()))


def score_runners_v13(df: pd.DataFrame) -> pd.DataFrame:
    if df.empty:
        return df
    df["Avg_LBH"] = df["Margins"].apply(lambda m: round(sum(m) / len(m), 2) if m else 4.0)

    def calc_strong_finish(row):
        margins = row["Margins"]
        improvement = max(0.0, (sum(margins[1:]) / len(margins[1:])) - margins[0]) if len(margins) >= 2 else 0.0
        return round((row["Close_Finishes"] * 1.8) + (improvement * 1.5), 2)

    df["Strong_Finish_Pts"] = df.apply(calc_strong_finish, axis=1)
    df["Score"] = (10.0 - (df["Avg_LBH"] * 1.15) + (df["Formline_Winners"] * 2.2) + (df["Formline_Placers"] * 1.3) + df["Strong_Finish_Pts"]).round(2)

    return df.sort_values(by=["Race", "Score", "Formline_Winners", "Avg_LBH", "No"], ascending=[True, False, False, True, True])


st.markdown("**Ready v13:** Paste Formgrids Racecards below (paste Race 1, then tap below it and paste Race 2, etc.).")
if "paste_box_v13" not in st.session_state:
    st.session_state["paste_box_v13"] = ""

col1, col2 = st.columns([1, 1])
with col1:
    analyze_clicked = st.button("🚀 Analyze Runners", type="primary", use_container_width=True)
with col2:
    if st.button("🗑️ Clear Box", use_container_width=True):
        st.session_state["paste_box_v13"] = ""
        st.rerun()

pasted_data = st.text_area("Tap & hold inside box -> Paste:", key="paste_box_v13", height=200)

if analyze_clicked:
    if not pasted_data.strip():
        st.error("Paste your copied Formgrids text first.")
    else:
        parsed_df = parse_formgrids_v13(pasted_data)
        if parsed_df.empty:
            st.warning("No runners detected. Showing lines 25–75 below so we can see how the horses are formatted:")
            sample_lines = [l.strip() for l in pasted_data.splitlines() if l.strip()][24:75]
            st.code("\n".join(sample_lines))
        else:
            scored_df = score_runners_v13(parsed_df)
            st.subheader("🎯 Top Selection Per Race")
            top_picks = scored_df.groupby("Race", as_index=False).first()
            st.dataframe(top_picks[["Race", "No", "Horse", "Score", "Strong_Finish_Pts", "Avg_LBH", "Formline_Winners"]], use_container_width=True, hide_index=True)

            st.subheader("📋 Full Field Rankings")
            for race_num, group in scored_df.groupby("Race"):
                with st.expander(f"Race {race_num} ({len(group)} runners)", expanded=True):
                    st.dataframe(group[["No", "Horse", "Score", "Strong_Finish_Pts", "Avg_LBH", "Formline_Winners", "Formline_Placers"]], use_container_width=True, hide_index=True)

