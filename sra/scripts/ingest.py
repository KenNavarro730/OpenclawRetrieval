#!/usr/bin/env python3
"""
Full ingestion script for the sra-ingest OpenClaw skill.
Streams data through the classifier and routes to appropriate stores.
Prints progress and final report for the OpenClaw agent to relay to the user.
"""
import argparse
import csv
import json
import os
import sys
import time
import yaml
from datetime import datetime
sys.path.insert(0, os.path.expanduser('~/workspace'))

from sra.classifier.column_classifier import ColumnClassifier
from sra.profiler.schema_profiler import SchemaProfiler
from sra.classifier.type_definitions import DataType, STORE_ROUTING
from sra.utils.chunked_reader import ChunkedReader
from sra.stores.structured_store import StructuredStore
from sra.stores.vector_store import VectorStore

GRAPH_BATCH_SLEEP_SECONDS = 2


def main():
    parser = argparse.ArgumentParser(description='Ingest data into SRA stores')
    parser.add_argument('--file', help='Path to data file')
    parser.add_argument('--dataset', required=True, help='Dataset name')
    parser.add_argument('--primary-key', help='Primary key column name')
    parser.add_argument('--override', action='append', default=[], help='col:type overrides')
    parser.add_argument('--graph-sample-rate', type=float, default=1.0)
    parser.add_argument('--skip-graph', action='store_true')
    parser.add_argument('--graph-only', action='store_true', help='Only send graph episodes; skip schema profiling, SQLite, and vectors')
    parser.add_argument('--skip-vectors', action='store_true')
    parser.add_argument('--batch-size', type=int, default=50, help='Graph episode batch size before throttling sleep (default: 50)')
    parser.add_argument('--resume', action='store_true')
    args = parser.parse_args()
    if args.batch_size <= 0:
        parser.error('--batch-size must be greater than 0')

    data_dir = os.path.expanduser('~/workspace/sra-data')
    os.makedirs(f'{data_dir}/structured', exist_ok=True)
    os.makedirs(f'{data_dir}/vectors', exist_ok=True)
    os.makedirs(f'{data_dir}/checkpoints', exist_ok=True)
    os.makedirs(f'{data_dir}/reports', exist_ok=True)
    os.makedirs(f'{data_dir}/schema_mappings', exist_ok=True)

    checkpoint_path = f'{data_dir}/checkpoints/{args.dataset}.json'

    if args.graph_only:
        if args.resume:
            print("ERROR: --resume is not supported with --graph-only")
            sys.exit(1)
        if args.skip_graph:
            print("ERROR: --skip-graph cannot be used with --graph-only")
            sys.exit(1)
        if not args.file:
            print("ERROR: --file required for --graph-only ingestion")
            sys.exit(1)
        _run_graph_only_ingest(args)
        return

    # Resume or fresh start
    if args.resume:
        if not os.path.exists(checkpoint_path):
            print("ERROR: No checkpoint found for this dataset")
            sys.exit(1)
        with open(checkpoint_path) as f:
            checkpoint = json.load(f)
        file_path = checkpoint['file_path']
        start_chunk = checkpoint['last_completed_chunk'] + 1
        classifications = checkpoint['classifications']
        primary_key = checkpoint['primary_key']
        total_rows = checkpoint.get('total_rows', 0)
        print(f"RESUMING ingestion from chunk {start_chunk}")
    else:
        file_path = args.file
        if not file_path:
            print("ERROR: --file required for new ingestion")
            sys.exit(1)
        start_chunk = 0

        # Classify schema
        profiler = SchemaProfiler()
        classifier = ColumnClassifier()
        profiles = profiler.profile_file(file_path, sample_size=10000)

        classifications = {}
        for col_name, profile in profiles.items():
            data_type, confidence = classifier.classify(col_name, profile)
            classifications[col_name] = {
                'type': data_type.value,
                'stores': STORE_ROUTING[data_type]
            }

        # Apply overrides
        for override in args.override:
            col, dtype = override.split(':', 1)
            data_type = DataType(dtype)
            classifications[col] = {
                'type': data_type.value,
                'stores': STORE_ROUTING[data_type]
            }

        primary_key = args.primary_key
        total_rows = profiler.get_total_rows(file_path)

    # Determine column routing
    structured_columns = []
    vector_columns = []
    graph_columns = []
    geospatial_columns = []

    for col, info in classifications.items():
        for store in info['stores']:
            if store == 'structured':
                structured_columns.append(col)
            elif store == 'vector':
                vector_columns.append(col)
            elif store == 'graph':
                graph_columns.append(col)
            elif store == 'geospatial':
                geospatial_columns.append(col)

    # Ensure primary key goes everywhere
    if primary_key:
        for col_list in [structured_columns, vector_columns, graph_columns]:
            if primary_key not in col_list:
                col_list.append(primary_key)

    # Initialize stores
    structured = StructuredStore(f'{data_dir}/structured/{args.dataset}.db')

    vector = None
    if vector_columns and not args.skip_vectors:
        vector = VectorStore(f'{data_dir}/vectors')

    # Stream and ingest
    reader = ChunkedReader()

    stats = {
        'structured_rows': 0,
        'vector_docs': 0,
        'graph_episodes': 0,
        'geospatial_points': 0,
        'errors': 0
    }

    start_time = time.time()
    chunk_num = 0
    graph_batch_num = 0

    for chunk in reader.read_chunks(file_path, chunk_size=10000):
        if chunk_num < start_chunk:
            chunk_num += 1
            continue

        # 1. Structured store (fast — bulk SQL insert)
        if structured_columns:
            struct_data = chunk[[c for c in structured_columns if c in chunk.columns]]
            rows_inserted = structured.bulk_insert(args.dataset, struct_data, primary_key)
            stats['structured_rows'] += rows_inserted

        # 2. Geospatial index (fast — R*Tree insert)
        lat_cols = [c for c, i in classifications.items()
                    if i['type'] == 'geospatial_coordinate' and 'lat' in c.lower()]
        lng_cols = [c for c, i in classifications.items()
                    if i['type'] == 'geospatial_coordinate' and ('lng' in c.lower() or 'lon' in c.lower())]
        if lat_cols and lng_cols:
            structured.index_spatial(args.dataset, chunk, primary_key, lat_cols[0], lng_cols[0])
            stats['geospatial_points'] += len(chunk)

        # 3. Vector store (medium — embedding computation)
        if vector and vector_columns and primary_key and primary_key in chunk.columns:
            text_cols = [c for c in vector_columns
                        if c in chunk.columns and c != primary_key]
            for text_col in text_cols:
                doc_rows = chunk[[primary_key, text_col]].dropna(subset=[primary_key, text_col])
                docs = doc_rows[text_col].astype(str).tolist()
                ids = doc_rows[primary_key].astype(str).tolist()
                metadatas = [
                    {'source_id': pk_id, 'column': text_col}
                    for pk_id in ids
                ]
                if docs:
                    collection_name = f"{args.dataset}_{text_col}"
                    vector.bulk_insert(collection_name, docs, metadatas, ids)
                    stats['vector_docs'] += len(docs)

        # 4. Graph episodes (slow — LLM calls, done via Graphiti REST API)
        if graph_columns and not args.skip_graph:
            # Build natural language episodes from entity/temporal columns
            entity_cols = [c for c, i in classifications.items()
                          if i['type'] == 'entity_reference']
            temporal_cols = [c for c, i in classifications.items()
                           if i['type'] in ('temporal_event', 'temporal_timestamp')]

            if entity_cols or temporal_cols:
                import random
                sample_indices = range(len(chunk))
                if args.graph_sample_rate < 1.0:
                    sample_size = max(1, int(len(chunk) * args.graph_sample_rate))
                    sample_indices = random.sample(range(len(chunk)), sample_size)

                episodes = []
                for idx in sample_indices:
                    row = chunk.iloc[idx]
                    episode = _build_episode(row, entity_cols, temporal_cols, primary_key, args.dataset)
                    if episode:
                        episodes.append(episode)

                if episodes:
                    for start in range(0, len(episodes), args.batch_size):
                        batch = episodes[start:start + args.batch_size]
                        graph_batch_num += 1
                        sleep_after = (start + args.batch_size) < len(episodes)
                        sent, errors = _send_episode_batch(
                            batch,
                            args.dataset,
                            graph_batch_num,
                            sleep_after=sleep_after
                        )
                        stats['graph_episodes'] += sent
                        stats['errors'] += errors

        # Save checkpoint
        chunk_num += 1
        checkpoint_data = {
            'file_path': file_path,
            'dataset': args.dataset,
            'last_completed_chunk': chunk_num,
            'total_rows': total_rows,
            'primary_key': primary_key,
            'classifications': classifications
        }
        with open(checkpoint_path, 'w') as f:
            json.dump(checkpoint_data, f)

        # Progress
        processed = min(chunk_num * 10000, total_rows)
        pct = (processed / total_rows * 100) if total_rows > 0 else 0
        elapsed = time.time() - start_time
        rate = processed / elapsed if elapsed > 0 else 0
        remaining = ((total_rows - processed) / rate) if rate > 0 else 0
        print(f"  Progress: {processed:,}/{total_rows:,} ({pct:.1f}%) | "
              f"{rate:.0f} rows/sec | ETA: {remaining/60:.1f} min")

    # Clean up checkpoint on success
    if os.path.exists(checkpoint_path):
        os.remove(checkpoint_path)

    elapsed_total = time.time() - start_time

    # Save schema mapping (other skills read this to know what's available)
    mapping = {
        'dataset': args.dataset,
        'file': file_path,
        'primary_key': primary_key,
        'total_rows': total_rows,
        'ingested_at': datetime.now().isoformat(),
        'columns': classifications,
        'stores_used': {
            'structured': len(structured_columns),
            'vector': len(vector_columns) if not args.skip_vectors else 0,
            'graph': len(graph_columns) if not args.skip_graph else 0,
            'geospatial': len(geospatial_columns)
        }
    }
    with open(f'{data_dir}/schema_mappings/{args.dataset}.yaml', 'w') as f:
        yaml.dump(mapping, f, default_flow_style=False)

    # Save full report
    report = {**mapping, 'stats': stats, 'elapsed_seconds': elapsed_total}
    with open(f'{data_dir}/reports/{args.dataset}_report.yaml', 'w') as f:
        yaml.dump(report, f, default_flow_style=False)

    # Print final report for the agent
    print(f"\n{'='*60}")
    print(f"INGESTION COMPLETE: {args.dataset}")
    print(f"{'='*60}")
    print(f"Total rows:     {total_rows:,}")
    print(f"Total time:     {elapsed_total:.1f} seconds ({elapsed_total/60:.1f} min)")
    print(f"Rate:           {total_rows/elapsed_total:.0f} rows/second" if elapsed_total > 0 else "Rate:           n/a")
    print()

    # STORE DISTRIBUTION — the agent reads this and tells the user
    total_cols = len(classifications)
    print("STORE DISTRIBUTION:")
    for store_name, col_count in mapping['stores_used'].items():
        pct = (col_count / total_cols * 100) if total_cols > 0 else 0
        bar = "█" * int(pct / 2)
        print(f"  {store_name:12s}: {col_count:3d}/{total_cols} columns ({pct:5.1f}%) {bar}")
    print()
    print("INGESTION STATS:")
    print(f"  Structured store:  {stats['structured_rows']:,} rows")
    print(f"  Vector store:      {stats['vector_docs']:,} documents embedded")
    print(f"  Knowledge graph:   {stats['graph_episodes']:,} episodes created")
    print(f"  Geospatial index:  {stats['geospatial_points']:,} points indexed")
    if stats['errors'] > 0:
        print(f"  ⚠️  Errors:        {stats['errors']}")
    print()
    print(f"Schema mapping saved: sra-data/schema_mappings/{args.dataset}.yaml")
    print(f"Full report saved:    sra-data/reports/{args.dataset}_report.yaml")
    print()
    print("MEMORY NOTE (write this to MEMORY.md):")
    print(f"  Dataset '{args.dataset}' ingested: {total_rows:,} rows, "
          f"{len(classifications)} columns. "
          f"Primary key: {primary_key}. "
          f"Stores: structured({mapping['stores_used']['structured']} cols), "
          f"vector({mapping['stores_used']['vector']} cols), "
          f"graph({mapping['stores_used']['graph']} cols), "
          f"geospatial({mapping['stores_used']['geospatial']} cols).")


def _run_graph_only_ingest(args):
    """Graph-only ingestion that streams CSV rows directly to Graphiti."""
    file_path = args.file
    if not os.path.exists(file_path):
        print(f"ERROR: File not found: {file_path}")
        sys.exit(1)

    total_rows = _count_csv_rows(file_path)
    stats = {
        'graph_episodes': 0,
        'errors': 0,
        'skipped_rows': 0
    }

    start_time = time.time()
    processed_rows = 0
    batch_num = 0
    pending_batch = []

    with open(file_path, newline='', encoding='utf-8') as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            processed_rows += 1
            episode = _build_episode(row, [], [], args.primary_key, args.dataset)
            if episode:
                pending_batch.append(episode)
            else:
                stats['skipped_rows'] += 1

            if len(pending_batch) >= args.batch_size:
                batch_num += 1
                sent, errors = _send_episode_batch(
                    pending_batch,
                    args.dataset,
                    batch_num,
                    sleep_after=True
                )
                stats['graph_episodes'] += sent
                stats['errors'] += errors
                pending_batch = []
                _print_graph_progress(processed_rows, total_rows, start_time, stats)

    if pending_batch:
        batch_num += 1
        sent, errors = _send_episode_batch(
            pending_batch,
            args.dataset,
            batch_num,
            sleep_after=False
        )
        stats['graph_episodes'] += sent
        stats['errors'] += errors

    _print_graph_progress(processed_rows, total_rows, start_time, stats)
    elapsed_total = time.time() - start_time

    print(f"\n{'='*60}")
    print(f"GRAPH-ONLY INGESTION COMPLETE: {args.dataset}")
    print(f"{'='*60}")
    print(f"Rows scanned:    {processed_rows:,}")
    print(f"Episodes sent:   {stats['graph_episodes']:,}")
    print(f"Rows skipped:    {stats['skipped_rows']:,}")
    if stats['errors'] > 0:
        print(f"Errors:          {stats['errors']:,}")
    print(f"Total time:      {elapsed_total:.1f} seconds ({elapsed_total/60:.1f} min)")


def _count_csv_rows(file_path):
    """Count data rows in a CSV file (excluding header)."""
    with open(file_path, newline='', encoding='utf-8') as handle:
        reader = csv.reader(handle)
        next(reader, None)
        return sum(1 for _ in reader)


def _print_graph_progress(processed_rows, total_rows, start_time, stats):
    """Print graph ingestion progress."""
    elapsed = time.time() - start_time
    rate = processed_rows / elapsed if elapsed > 0 else 0
    pct = (processed_rows / total_rows * 100) if total_rows > 0 else 0
    print(f"  Progress: {processed_rows:,}/{total_rows:,} ({pct:.1f}%) | "
          f"{rate:.0f} rows/sec | episodes: {stats['graph_episodes']:,} | "
          f"skipped: {stats['skipped_rows']:,} | errors: {stats['errors']:,}")


def _send_episode_batch(episodes, group_id, batch_num, sleep_after):
    """Send one batch of episodes and optionally throttle before next batch."""
    sent = 0
    errors = 0
    for episode_text in episodes:
        if _send_to_graphiti(episode_text, group_id):
            sent += 1
        else:
            errors += 1
    print(f"  Graph batch {batch_num}: sent {sent}/{len(episodes)} episodes")
    if sleep_after:
        print(f"  Sleeping {GRAPH_BATCH_SLEEP_SECONDS}s to let Graphiti queue drain...")
        time.sleep(GRAPH_BATCH_SLEEP_SECONDS)
    return sent, errors


def _is_missing(value):
    """Return True for null-ish values from CSV rows or DataFrame rows."""
    if value is None:
        return True
    if isinstance(value, str):
        stripped = value.strip()
        return not stripped or stripped.lower() in {'nan', 'nat', 'none', 'null'}
    try:
        return value != value
    except Exception:
        return False


def _build_episode(row, entity_cols, temporal_cols, primary_key, dataset_name):
    """Build a natural language episode from a row for Graphiti ingestion."""
    from datetime import datetime

    def _val(col):
        """Get a non-null string value from the row, or None."""
        v = row.get(col)
        if _is_missing(v):
            return None
        s = str(v).strip()
        return s if s else None

    def _num(col):
        """Get a numeric value, or None."""
        v = row.get(col)
        if _is_missing(v):
            return None
        try:
            return int(float(v))
        except (ValueError, TypeError):
            return None

    def _fmt_date(date_str):
        """Format a date string like '2023-09-23' to 'September 23, 2023'."""
        if not date_str:
            return None
        try:
            dt = datetime.strptime(str(date_str).strip()[:10], "%Y-%m-%d")
            return dt.strftime("%B %-d, %Y")
        except (ValueError, TypeError):
            return date_str

    def _fmt_price(amount):
        """Format a number as currency."""
        if amount is None or amount == 0:
            return None
        return f"${amount:,}"

    # Build rich natural language sentence
    sentences = []

    # Core transaction sentence
    sale_date = _fmt_date(_val('sale_date'))
    buyer = _val('buyer_name')
    seller = _val('seller_name')
    address = _val('address')
    apt = _val('apartment_number')
    neighborhood = _val('neighborhood')
    borough = _val('borough')
    price = _fmt_price(_num('sale_price'))

    location_parts = []
    if address:
        addr = address
        if apt:
            addr += f" {apt}"
        location_parts.append(addr)
    if neighborhood:
        location_parts.append(neighborhood)
    if borough:
        location_parts.append(borough)
    location = ", ".join(location_parts) if location_parts else "an unknown location"

    if sale_date and buyer and seller and price:
        sentences.append(
            f"On {sale_date}, {buyer} purchased the property at {location} from {seller} for {price}."
        )
    elif sale_date and buyer and seller:
        sentences.append(
            f"On {sale_date}, {buyer} acquired the property at {location} from {seller}."
        )
    elif buyer and seller:
        sentences.append(
            f"{buyer} purchased the property at {location} from {seller}."
        )

    # Brokerage sentence
    agent = _val('listing_agent')
    brokerage = _val('brokerage')
    if agent and brokerage:
        sentences.append(f"The transaction was brokered by {agent} of {brokerage}.")
    elif agent:
        sentences.append(f"The listing agent was {agent}.")

    # Property details sentence
    prop_type = _val('property_type')
    total_units = _num('total_units')
    sqft = _num('gross_sqft')
    year_built = _num('year_built')

    detail_parts = []
    if prop_type:
        detail_parts.append(f"a {prop_type}")
    if total_units and total_units > 0:
        detail_parts.append(f"with {total_units} unit{'s' if total_units != 1 else ''}")
    if sqft and sqft > 0:
        detail_parts.append(f"and {sqft:,} sqft")
    if year_built and year_built > 0:
        detail_parts.append(f"built in {year_built}")

    if detail_parts:
        sentences.append("The property is " + " ".join(detail_parts) + ".")

    # Buyer/seller type context
    buyer_type = _val('buyer_type')
    seller_type = _val('seller_type')
    if buyer_type or seller_type:
        type_parts = []
        if buyer and buyer_type:
            type_parts.append(f"{buyer} is {'an' if buyer_type == 'INDIVIDUAL' else 'a'} {buyer_type.lower()}")
        if seller and seller_type:
            type_parts.append(f"{seller} is {'an' if seller_type == 'INDIVIDUAL' else 'a'} {seller_type.lower()}")
        if type_parts:
            sentences.append(" and ".join(type_parts) + ".")

    # Record ID
    pk_val = _val(primary_key) if primary_key else None
    if pk_val:
        sentences.append(f"Record ID: {pk_val}.")

    if len(sentences) < 2:
        return None

    return " ".join(sentences)


def _send_to_graphiti(episode_text, group_id):
    """Send an episode to Graphiti REST API via POST /messages."""
    import urllib.request, urllib.error, json
    from datetime import datetime, timezone
    url = "http://localhost:8001/messages"
    data = json.dumps({
        "group_id": group_id,
        "messages": [{
            "content": episode_text,
            "name": f"data-ingest-{group_id}",
            "role_type": "system",
            "role": "sra-ingest",
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "source_description": "Automated data ingestion"
        }]
    }).encode('utf-8')
    req = urllib.request.Request(url, data=data,
                                 headers={'Content-Type': 'application/json'},
                                 method='POST')
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            return resp.status in (200, 202)
    except urllib.error.HTTPError:
        return False
    except Exception:
        return False


if __name__ == '__main__':
    main()
