"""Fixture-first discovery to research-prompt pipeline; never publishes."""
import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from .config import load_settings
from .db import connect, add_topic
from .discovery import FixtureProvider, rank
from .recovery import run_stage
from ..cli import brief_errors, build_prompt


def run(fixture, brief_path, database, output_dir, now):
    settings = load_settings()
    out = Path(output_dir); out.mkdir(parents=True, exist_ok=True)
    records = FixtureProvider(fixture).discover()
    # Provider owns provenance; fixture records cannot label themselves as live.
    for item in records: item['source_type'] = 'fixture'
    with connect(database) as con:
        prior = [row[0] for row in con.execute('SELECT title FROM topics')]
        ranked = rank(records, now, prior, settings['trend_scoring_weights'])
        rank_path = out / 'ranked.json'
        rank_path.write_text(json.dumps(ranked, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
        selected = next((x for x in ranked if x['eligible']), None)
        if selected is None: return {'status': 'deferred', 'reason': 'no eligible candidate', 'ranked': str(rank_path)}
        brief = json.loads(Path(brief_path).read_text(encoding='utf-8'))
        # Exact topic binding avoids attaching a well-sourced brief to an unrelated trend.
        if brief.get('topic') != selected['title']:
            return {'status': 'deferred', 'reason': 'research brief topic does not match selected title', 'ranked': str(rank_path)}
        errors = brief_errors(brief)
        if errors: return {'status': 'deferred', 'reason': 'research brief unapproved or incomplete', 'errors': errors, 'ranked': str(rank_path)}
        topic_id = add_topic(con, selected['title'], selected['video_url'], selected['score'])
        def write_prompts():
            paths = []
            for fmt in ('long', 'short'):
                p = out / f'{fmt}_prompt.md'
                p.write_text(build_prompt(brief, fmt), encoding='utf-8')
                paths.append(str(p))
            return paths
        prompts = run_stage(con, topic_id, 'script', write_prompts, settings['retries']['max_attempts'])
        return {'status': 'drafting_pending', 'topic_id': topic_id, 'ranked': str(rank_path), 'prompts': prompts,
                'reason': 'No automatic verified research, model, media or publisher configured; no publication permitted.'}


def main():
    p = argparse.ArgumentParser(description='Run a safe, fixture-only discovery to prompt demo')
    p.add_argument('--fixture', required=True); p.add_argument('--brief', required=True)
    p.add_argument('--db', required=True); p.add_argument('--output', required=True)
    p.add_argument('--now', help='ISO-8601 date with timezone, for reproducible fixtures')
    a = p.parse_args()
    now = datetime.fromisoformat(a.now.replace('Z', '+00:00')) if a.now else datetime.now(timezone.utc)
    try:
        result = run(a.fixture, a.brief, a.db, a.output, now)
        print(json.dumps(result, ensure_ascii=False, indent=2))
    except (OSError, ValueError, KeyError, TypeError) as exc:
        p.exit(1, f'Pipeline error: {type(exc).__name__}\n')


if __name__ == '__main__': main()
