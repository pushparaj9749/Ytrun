"""Safe foundation smoke run: initializes local DB; no external calls."""
import argparse
from .config import load_settings, publish_policy
from .db import connect


def main():
    parser = argparse.ArgumentParser(description='RAAZVERSE foundation safety check (no publishing)')
    parser.add_argument('--config', default=None)
    parser.add_argument('--db', default=None, help='Override local database path')
    args = parser.parse_args()
    settings = load_settings(args.config) if args.config else load_settings()
    with connect(args.db or settings['storage']['database_path']) as db:
        count = db.execute('SELECT COUNT(*) FROM topics').fetchone()[0]
    policy = publish_policy(settings)
    print('Foundation initialized. Stored topics:', count)
    print('Publishing policy eligible:', policy['eligible'])
    print('Testing mode:', settings['automation']['testing_mode'])
    print('No topic discovery, rendering, or upload is implemented.')


if __name__ == '__main__': main()
