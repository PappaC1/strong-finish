import re
import pandas as pd
import streamlit as st

st.set_page_config(page_title="SA Formgrids + Card B Strong Finish (v15)", layout="wide")
st.title("🇿🇦 SA Multi-Race Formline & Strong Finish (v15)")


def clean_horse_name(raw_name: str) -> str:
    name = re.sub(r"\([A-Z]{2,4}\)", "", raw_name).replace("*", "")
    return re.sub(r"\s+", " ", name).strip().upper()


def extract_margins_from_prev_runs(prev_str: str) -> list:
    nums = re.findall(r"\d{1,2}\.\d{2}", prev_str)
    margins = [float(x) for x in nums if 0.0 <= float(x) <= 50.0]
    return list(reversed(margins))


def parse_card_b(lines: list) -> pd.DataFrame:
    races = {}
    current_race = None
    race_counter = 0
    last_horse_no = 0
    current_key = None

    header_re = re.compile(
        r"^(?P<No>\d{1,2})\s+"
        r"(?P<Horse>[A-Z0-9\'\-\*\(\)\s]{2,32}?)\s+"
        r"(?:[A-Z]\s+\d{2,3}\s+\d+\s+[a-z]\s+[A-Z]{1,3}\s+)?"
        r"(?P<Wt>\d{2}(?:\.\d)?)\s+"
        r"(?P<Draw>\d{1,2})\s+"
        r"T:\s*(?P<Trainer>.*?)\s+"
        r"J:\s*(?P<Jockey>.*)$",
        re.IGNORECASE,
    )

    run_re = re.compile(
        r"^\d{2}\s+[A-Za-z]{3}\s+\d{4}.*?"
        r"\b(?P<Pos800>\d{1,2})\s+\d+(?:\.\d+)?\s+"
        r"(?P<Pos400>\d{1,2})\s+\d+(?:\.\d+)?\s+"
        r"(?P<Fin>\d{1,2})\s+"
        r"(?P<LBH>-?\d{1,2}\.\d{2})\s+"
        r"(?P<Winner>[A-Z0-9\'\-\*\(\)\s]+?)\s+"
        r"(?P<Dist>\d{3,4})\s+"
        r"(?P<Time>\d{2,3}\.\d{2})"
        r"(?:\s+(?P<Formline>\d{1,3}(?:\.\d+)?)%)?$",
        re.IGNORECASE,
    )

    for line in lines:
        upper = line.upper().strip()

        m_race = re.match(r"^(?:RACE|R)\s*:?\s*(\d{1,2})\b", upper)
        if m_race and 1 <= int(m_race.group(1)) <= 12 and len(upper) <= 25:
            current_race = int(m_race.group(1))
            race_counter = max(race_counter, current_race)
            last_horse_no = 0
            current_key = None
            continue

        if re.match(r"^TIME:\s*\d{1,2}:\d{2}", upper):
            if current_race is None or last_horse_no > 0:
                race_counter += 1
                current_race = race_counter
                last_horse_no = 0
                current_key = None
            continue

        m_head = header_re.match(line)
        if m_head:
            h_no = int(m_head.group("No"))
            h_name = clean_horse_name(m_head.group("Horse"))
            jockey = m_head.group("Jockey").strip()
            trainer = m_head.group("Trainer").strip()

            if "SCRATCHED" in jockey.upper() or "SCRATCHED" in upper:
                current_key = None
                continue

            if 1 <= h_no <= 24 and len(h_name) >= 3:
                if current_race is None:
                    race_counter = 1
                    current_race = 1
                elif h_no <= last_horse_no and last_horse_no >= 3:
                    race_counter += 1
                    current_race = race_counter

                last_horse_no = h_no
                current_key = (current_race, h_no)
                races[current_key] = {
                    "Race": current_race,
                    "No": h_no,
                    "Horse": h_name,
                    "Draw": int(m_head.group("Draw")),
                    "Margins": [],
                    "Pos_Gains": [],
                    "Formline_Pcts": [],
                    "Close_Finishes": 0,
                    "Formline_Winners": 0,
                    "Formline_Placers": 0,
                    "Jockey": jockey,
                    "Trainer": trainer,
                }
            continue

        if current_key and current_key in races:
            m_run = run_re.match(line)
            if m_run:
                lbh = float(m_run.group("LBH"))
                pos800 = int(m_run.group("Pos800"))
                pos400 = int(m_run.group("Pos400"))
                fin = int(m_run.group("Fin"))
                fl_pct = float(m_run.group("Formline")) if m_run.group("Formline") else 0.0

                races[current_key]["Margins"].insert(0, lbh)
                gain = max(0, max(pos800, pos400) - fin)
                races[current_key]["Pos_Gains"].insert(0, gain)
                if fl_pct > 0:
                    races[current_key]["Formline_Pcts"].insert(0, fl_pct)
                if lbh <= 1.50:
                    races[current_key]["Close_Finishes"] += 1

    return pd.DataFrame(list(races.values()))


def parse_formgrids_v14(raw_text: str) -> pd.DataFrame:
    lines = [line.strip() for line in raw_text.splitlines() if line.strip()]

    if any("800 LB-8" in ln.upper() or (" T:" in ln.upper() and " J:" in ln.upper()) for ln in lines):
        df_b = parse_card_b(lines)
        if not df_b.empty:
            return df_b

    races = {}
    current_race = None
    race_counter = 0
    last_horse_no = 0

    for line in lines:
        upper = line.upper().strip()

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

        m_row = re.search(
            r"^(.*?)\t+(\d{1,2})\t+([A-Z][A-Z\s\'\-\*\(\)]{2,32}?)\t+(\d{1,3}|First timer)\t+Bet note",
            line,
            re.IGNORECASE,
        )
        if not m_row:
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
                    race_counter += 1
                    current_race = race_counter

                last_horse_no = h_no
                margins = extract_margins_from_prev_runs(prev_runs_raw)
                close_fin = sum(1 for m in margins if m <= 1.50)

                parts = [p.strip() for p in line.split("\t") if p.strip()]
                jockey = parts[-1] if len(parts) >= 2 else ""
                trainer = parts[-2] if len(parts) >= 3 else ""

                key = (current_race, h_no)
                races[key] = {
                    "Race": current_race,
                    "No": h_no,
                    "Horse": h_name,
                    "Draw": 0,
                    "Margins": margins,
                    "Pos_Gains": [],
                    "Formline_Pcts": [],
                    "Close_Finishes": close_fin,
                    "Formline_Winners": 0,
                    "Formline_Placers": 0,
                    "Jockey": jockey,
                    "Trainer": trainer,
                }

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


def score_runners_v15(df: pd.DataFrame) -> pd.DataFrame:
    if df.empty:
        return df

    df["Avg_LBH"] = df["Margins"].apply(
        lambda m: round(sum(max(0.0, x) for x in m[:4]) / len(m[:4]), 2) if m else 6.5
    )
    df["Last_Run_LBH"] = df["Margins"].apply(lambda m: m[0] if m else 6.5)

    def calc_strong_finish(row):
        margins = [max(0.0, x) for x in row["Margins"][:5]]
        improvement = (
            max(0.0, (sum(margins[1:]) / len(margins[1:])) - margins[0])
            if len(margins) >= 2
            else 0.0
        )
        gains = row.get("Pos_Gains", [])[:4]
        avg_pass_gain = (sum(gains) / len(gains)) if gains else 0.0
        win_bonus = sum(1.2 for x in row["Margins"][:4] if x < 0)
        return round((row["Close_Finishes"] * 1.4) + (improvement * 1.3) + (avg_pass_gain * 0.65) + win_bonus, 2)

    def calc_formline_bonus(row):
        fl_pcts = row.get("Formline_Pcts", [])[:4]
        pct_bonus = (sum(fl_pcts) / len(fl_pcts)) * 0.12 if fl_pcts else 0.0
        return round((row["Formline_Winners"] * 2.2) + (row["Formline_Placers"] * 1.3) + pct_bonus, 2)

    df["Strong_Finish_Pts"] = df.apply(calc_strong_finish, axis=1)
    df["Formline_Pts"] = df.apply(calc_formline_bonus, axis=1)
    df["Avg_Pass_Gain"] = df["Pos_Gains"].apply(lambda g: round(sum(g[:4]) / len(g[:4]), 1) if g else 0.0)

    df["Score"] = (
        12.0
        - (df["Avg_LBH"] * 1.10)
        + df["Formline_Pts"]
        + df["Strong_Finish_Pts"]
    ).round(2)

    return df.sort_values(
        by=["Race", "Score", "Last_Run_LBH", "Avg_LBH", "No"],
        ascending=[True, False, True, True, True],
    )


st.markdown("**Ready v15:** Supports **Card B** (with 800m/400m sectional gains & Formline %) as well as **All Cards / Card A**.")
if "paste_box_v15" not in st.session_state:
    st.session_state["paste_box_v15"] = ""

col1, col2 = st.columns([1, 1])
with col1:
