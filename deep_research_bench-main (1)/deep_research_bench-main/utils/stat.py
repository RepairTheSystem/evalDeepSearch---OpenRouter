import os
import argparse
from utils import load_jsonl, parse_ids_arg, filter_jsonl_by_ids
from tqdm import tqdm

if __name__ == "__main__":

    parser = argparse.ArgumentParser()
    parser.add_argument("--input_path", type=str, required=True)
    parser.add_argument("--output_path", type=str, required=True)
    parser.add_argument("--ids", type=str, default=None, help="Comma-separated task IDs or ranges to process")
    args = parser.parse_args()

    total_citations = 0
    total_valid_citations = 0
    total_num = 0
    total_usage = [0, 0]

    selected_ids = parse_ids_arg(args.ids)
    data = load_jsonl(args.input_path)
    data = filter_jsonl_by_ids(data, selected_ids)

    for d in tqdm(data):
        if not d['citations']:
            continue
        for c in d['citations_deduped'].values():
            if c['validate_error'] is not None:
                continue
            for _c in c['validate_res']:
                if _c['result'] != 'unknown':
                    total_citations += 1
                    if _c['result'] == 'supported':
                        total_valid_citations += 1


        total_num += 1



    with open(args.output_path, 'w', encoding='utf-8') as f:
        f.write(f'total_citations: {total_citations/total_num}\n')
        f.write(f'total_valid_citations: {total_valid_citations/total_num}\n')
        f.write(f'valid_rate: {total_valid_citations / total_citations}\n')
