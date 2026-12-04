import re
import pandas as pd
import streamlit as st

st.set_page_config(page_title="SA Formgrids + Strong Finish (v11)", layout="wide")
st.title("🇿🇦 SA Multi-Race Formline & Strong Finish (v11)")


def clean_horse_name(raw_name: str) -> str:
    name = re.sub(r"\([A-Z]{2,4}\)", "", raw_name).replace("*", "")
    return re.sub(r"\s+", " ", name).strip().upper()


def parse_formgrids_v11(raw_text: str) -> pd.DataFrame:
    lines = [line.strip() for line in raw_text.splitlines() if line.strip()]
    races = {}
    current_race = None
    current_key = None

    blocked_terms = {
        "COMING OUT TO WIN", "COMING OUT TO WIN/2ND", "WINS", "2ND'S",
        "FORM SOURCE", "FIN LBH", "DR WGHT", "MONTHS", "DAYS", "WEEKS",
        "GOING BACK", "RACECARD", "FORMLINES", "RESULTS", "ENTRIES",
        "BET NOTE", "JOCKEY", "TRAINER", "EQUIP", "FIRST TIMER",
        "PREVIOUS RACES", "HORSE", "AGE", "SEX", "SCRATCHED", "SHARE",
        "BUY OUR PROGRAMMERS A COFFEE", "CORPORATE & LEGAL", "DISCLAIMER",
        "PRIVACY POLICY", "COOKIE POLICY", "ALL RIGHTS RESERVED"
    }

    def is_valid_name(name: str) -> bool:
        name = clean_horse_name(name)
        if len(name) < 3 or name in blocked_terms:
            return False
        blocked_substrings = [
            "COMING OUT", "MONTHS", "FORMGRIDS", "COPYRIGHT", "WATCHLIST",
            "HOLLYWOODBETS", "MAIDEN", "HANDICAP", "PLATE", "STAKES",
            "TURF CLUB", "PRIZE", "WORK RIDERS", "METRES", "TURF", "POLYTRACK",
            "GOING:", "PENETROMETER", "FALSE RAIL"
        ]
        if any(t in name for t in blocked_substrings):
            return False
        # Reject lines that look like jockey/trainer initials (e.g., "G VAN NIEKERK", "S KHUMALO")
        if re.match(r"^[A-Z]\s+[A-Z]{2,}", name) and len(name.split()) <= 3:
            return False
        return bool(re.search(r"[A-Z]{3,}", name))

    def detect_race_header(line: str, next_line: str = ""):
        upper = line.upper().strip()
        # Ignore past-performance date lines (e.g., "2026-11-15 Kenilworth 1200m...")
        if re.match(r"^\d{4}-\d{2}-\d{2}", upper):
            return None

        # Pattern 1: "Race 1", "RACE 4 - 14:20", "R4 14:20"
        m = re.match(r"^(?:RACE|R)\s*:?\s*(\d{1,2})\b(?:\s*[-–:|]\s*\d{1,2}[:.]\d{2}|\s+\d{1,2}[:.]\d{2}|\s*$|\s+[A-Z])", upper)
        if m and 1 <= int(m.group(1)) <= 12:
            # Ensure it's not a horse row like "4 ABOVE THE HORIZON"
            rest = upper[m.end():].strip()
            if not rest or any(k in upper for k in ["RACE", ":", "M", "PLATE", "HANDICAP", "MAIDEN", "STAKES", "MR "]):
                return int(m.group(1))

        # Pattern 2: Header contains "RACE X" anywhere alongside a time (14:25) or distance (1200m)
        m_mid = re.search(r"\bRACE\s+(\d{1,2})\b", upper)
        if m_mid and 1 <= int(m_mid.group(1)) <= 12:
            if re.search(r"\b\d{1,2}:\d{2}\b|\b\d{3,4}\s*M\b", upper) or len(upper) <= 25:
                return int(m_mid.group(1))

        # Pattern 3: Mobile copy-paste splits "Race 4" onto one line and "14:25 - 1200m" on the next
        m_solo = re.match(r"^(?:RACE|R)\s*(\d{1,2})$", upper)
        if m_solo and 1 <= int(m_solo.group(1)) <= 12:
            return int(m_solo.group(1))

        return None

    # PASS 1: Extract Race Numbers and Runners
    for i, line in enumerate(lines):
        next_l = lines[i + 1] if i + 1 < len(lines) else ""
        r_found = detect_race_header(line, next_l)
        if r_found is not None:
            current_race = r_found
            continue

        # Skip header/footer junk before Race 1 is detected
        if current_race is None:
            continue

        # Case A: Number and Horse Name on the same line (e.g., "2 ABOVE THE HORIZON (AUS) 60.0 (12)")
        m_same = re.match(r"^(?:form\d+\.\d+\s+)?(\d{1,2})\s+([A-Z][A-Z\s\'\-\*\(\)]{2,32}?)(?=\s+(?:\d{1,3}(?:\.\d)?\b|Bet note|First timer|\(\d+\)|[A-Z][a-z]+)|$)", line)
        if m_same:
            h_no = int(m_same.group(1))
            h_name = clean_horse_name(m_same.group(2))
            if 1 <= h_no <= 24 and is_valid_name(h_name):
                key = (current_race, h_no)
                if key not in races:
                    races[key] = {
                        "Race": current_race, "No": h_no, "Horse": h_name,
                        "Margins": [], "Formline_Winners": 0,
                        "Formline_Placers": 0, "Close_Finishes": 0
                    }
                continue

        # Case B: Mobile copy-paste puts Horse Number on one line and Horse Name on the next line
        if re.match(r"^(\d{1,2})$", line) and i + 1 < len(lines):
            h_no = int(line)
            raw_next = lines[i + 1].strip()
            next_clean = clean_horse_name(raw_next)
            # Ensure next line is uppercase horse name (not a date, weight, or mixed-case jockey)
            if 1 <= h_no <= 24 and raw_next.isupper() and is_valid_name(next_clean):
                key = (current_race, h_no)
                if key not in races:
                    races[key] = {
                        "Race": current_race, "No": h_no, "Horse": next_clean,
                        "Margins": [], "Formline_Winners": 0,
                        "Formline_Placers": 0, "Close_Finishes": 0
                    }

    # PASS 2: Extract Formlines & Margins per Race
    current_race = None
    current_key = None
    for i, line in enumerate(lines):
        next_l = lines[i + 1] if i + 1 < len(lines) else ""
        r_found = detect_race_header(line, next_l)
        if r_found is not None:
            current_race = r_found
            current_key = None
            continue

        if current_race is None:
            continue

        upper_line = clean_horse_name(line)

        # Match active horse context within current_race
        for (r_no, h_no), data in races.items():
            if r_no == current_race and re.search(rf"(?:^|[·•\-\*]|\b{h_no})\s*{re.escape(data['Horse'])}\b", upper_line):
                current_key = (r_no, h_no)
                break

        # Match past run lines containing horse name + LBH margin (e.g., "2 ABOVE THE HORIZON 1.25 60.0")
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

        # Match formline summary rows (e.g., "• HORSE A 2 HORSE B 3 1.50")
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


def score_runners_v11(df: pd.DataFrame) -> pd.DataFrame:
    if df.empty:
        return df
    df["Avg_LBH"] = df["Margins"].apply(lambda m: round(sum(m) / len(m), 2) if m else 4.0)

    def calc_strong_finish(row):
        margins = row["Margins"]
        improvement = max(0.0, (sum(margins[1:]) / len(margins[1:])) - margins[0]) if len(margins) >= 2 else 0.0
        return round((row["Close_Finishes"] * 1.8) + (improvement * 1.5), 2)

    df["Strong_Finish_Pts"] = df.apply(calc_strong_finish, axis=1)
    df["Score"] = (
        10.0
        - (df["Avg_LBH"] * 1.15)
        + (df["Formline_Winners"] * 2.2)
        + (df["Formline_Placers"] * 1.3)
        + df["Strong_Finish_Pts"]
    ).round(2)

    # Secondary sort on Formline_Winners, Avg_LBH, and Horse No prevents random tie flips (6/2 vs 2/6)
    return df.sort_values(
        by=["Race", "Score", "Formline_Winners", "Avg_LBH", "No"],
        ascending=[True, False, False, True, True]
    )
