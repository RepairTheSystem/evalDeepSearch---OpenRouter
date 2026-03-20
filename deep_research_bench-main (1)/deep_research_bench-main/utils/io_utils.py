import json


def load_jsonl(file_path):
    data = []
    with open(file_path, "r", encoding="utf-8") as f:
        for line in f.readlines():
            if line.strip():
                data.append(json.loads(line.strip()))
    return data


def parse_ids_arg(ids_arg):
    if not ids_arg:
        return None

    selected_ids = set()
    for raw_part in ids_arg.split(","):
        part = raw_part.strip()
        if not part:
            continue

        if "-" in part:
            start_str, end_str = part.split("-", 1)
            if start_str.strip().isdigit() and end_str.strip().isdigit():
                start_id = int(start_str)
                end_id = int(end_str)
                if start_id > end_id:
                    start_id, end_id = end_id, start_id
                for item_id in range(start_id, end_id + 1):
                    selected_ids.add(str(item_id))
                continue

        selected_ids.add(part)

    return selected_ids or None


def filter_jsonl_by_ids(data, selected_ids):
    if not selected_ids:
        return data
    return [item for item in data if str(item.get("id")) in selected_ids]
