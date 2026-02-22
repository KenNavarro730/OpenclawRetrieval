#!/usr/bin/env python3
"""
Schema analysis script for the sra-ingest OpenClaw skill.
Prints a formatted table showing column classifications and routing.
The OpenClaw agent reads this output and presents it to the user.
"""
import argparse, sys, os
sys.path.insert(0, os.path.expanduser('~/workspace'))

from sra.classifier.column_classifier import ColumnClassifier
from sra.profiler.schema_profiler import SchemaProfiler
from sra.classifier.type_definitions import STORE_ROUTING


def main():
    parser = argparse.ArgumentParser(description='Analyze data file schema for SRA routing')
    parser.add_argument('--file', required=True, help='Path to data file')
    parser.add_argument('--sample-size', type=int, default=10000, help='Rows to sample')
    args = parser.parse_args()

    profiler = SchemaProfiler()
    classifier = ColumnClassifier()

    # Profile the file
    profiles = profiler.profile_file(args.file, args.sample_size)
    total_rows = profiler.get_total_rows(args.file)

    # Classify each column
    classifications = {}
    ambiguous = []
    for col_name, profile in profiles.items():
        data_type, confidence = classifier.classify(col_name, profile)
        stores = STORE_ROUTING[data_type]
        classifications[col_name] = {
            'type': data_type.value,
            'confidence': confidence,
            'stores': stores,
            'sample_values': profile.get('sample_values', [])[:5]
        }
        if confidence < 0.7:
            ambiguous.append(col_name)

    # Print formatted output for the agent to read
    print(f"=== SCHEMA ANALYSIS: {os.path.basename(args.file)} ===")
    print(f"Total rows: {total_rows:,}")
    print(f"Total columns: {len(classifications)}")
    print()

    # Compute store distribution
    store_counts = {"structured": 0, "vector": 0, "graph": 0, "geospatial": 0}
    for col, info in classifications.items():
        for store in info['stores']:
            store_counts[store] += 1
    total_assignments = sum(store_counts.values())

    print("STORE DISTRIBUTION (by column routing):")
    for store, count in store_counts.items():
        pct = (count / total_assignments * 100) if total_assignments > 0 else 0
        bar = "█" * int(pct / 2)
        print(f"  {store:12s}: {count:3d} columns ({pct:5.1f}%) {bar}")
    print()

    print(f"{'COLUMN':<30s} {'TYPE':<25s} {'CONF':>5s}  {'STORES':<30s} {'SAMPLES'}")
    print("-" * 120)
    for col, info in classifications.items():
        samples = str(info['sample_values'][:3])
        if len(samples) > 40:
            samples = samples[:37] + "..."
        print(f"{col:<30s} {info['type']:<25s} {info['confidence']:5.2f}  {', '.join(info['stores']):<30s} {samples}")

    if ambiguous:
        print(f"\n⚠️  LOW CONFIDENCE COLUMNS ({len(ambiguous)}):")
        print(f"   These columns may be misclassified: {', '.join(ambiguous)}")
        print(f"   Consider using --override to manually set their types.")

    # Auto-detect primary key candidates
    pk_candidates = [col for col, info in classifications.items()
                     if info['type'] == 'identifier' and info['confidence'] > 0.8]
    if pk_candidates:
        print(f"\n🔑 PRIMARY KEY CANDIDATES: {', '.join(pk_candidates)}")
    else:
        print(f"\n⚠️  No clear primary key detected. You should specify one with --primary-key")


if __name__ == '__main__':
    main()
