import csv
import io


def csv_cell(value):
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@", "\t", "\r")):
        return "'" + value
    return value


def case_matches_csv(case_id, case_name, rows):
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer)
    writer.writerow([
        "case_id", "case_name", "video_id", "video_filename", "video_status",
        "match_id", "timestamp_seconds", "confidence_percent",
        "verification_status", "verified_by", "verified_at", "quality_score",
    ])
    for row in rows:
        writer.writerow([
            case_id, csv_cell(case_name), row["video_id"],
            csv_cell(row["filename"]), row["video_status"], row["match_id"],
            row["frame_timestamp"], row["confidence_pct"],
            row["verification_status"], csv_cell(row["verified_by"]),
            row["verified_at"], row["quality_score"],
        ])
    return "\ufeff" + buffer.getvalue()
