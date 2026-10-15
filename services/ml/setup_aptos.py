"""Download APTOS 2019 and record the directory kagglehub actually returned.

No Kaggle token is read from or written to this repository. Authentication is
whatever local mechanism kagglehub already supports.
"""
import argparse
import json
import sys
from pathlib import Path

from ml_config import DATA_ROOT
from datasets import snapshot, validate


def main():
    parser = argparse.ArgumentParser(description='Explicit optional APTOS download')
    parser.add_argument('--download', action='store_true')
    args = parser.parse_args()
    if not args.download:
        print('No download started. Pass --download after accepting the dataset terms.')
        return 2
    destination = DATA_ROOT / 'aptos2019'
    if (destination / 'source.json').exists():
        print('source.json already exists; use the existing dataset or a separate DATA_ROOT.', file=sys.stderr)
        return 1
    try:
        import kagglehub
    except ImportError:
        print('kagglehub is not installed. Install services/ml/requirements-download.txt in an optional download environment.', file=sys.stderr)
        return 1
    try:
        returned = Path(kagglehub.competition_download('aptos2019-blindness-detection')).resolve()
    except Exception as exc:
        print('APTOS download blocked.', file=sys.stderr)
        print('kagglehub could not authenticate or download aptos2019-blindness-detection.', file=sys.stderr)
        print('Use its standard local Kaggle authentication (typically %USERPROFILE%\\.kaggle\\kaggle.json or KAGGLE_API_TOKEN).', file=sys.stderr)
        print('This repository does not store credentials, and no dataset files were invented.', file=sys.stderr)
        print(f'{type(exc).__name__}: {exc}', file=sys.stderr)
        return 2
    if not returned.is_dir():
        print(f'kagglehub returned a non-directory path: {returned}', file=sys.stderr)
        print('The loader needs the extracted competition directory that kagglehub returns.', file=sys.stderr)
        return 1
    discovered = snapshot(returned)
    destination = DATA_ROOT / 'aptos2019'
    destination.mkdir(parents=True, exist_ok=True)
    payload = {
        'competition': 'aptos2019-blindness-detection',
        'kagglehubReturnPath': str(returned),
        'inspectedRoot': str(returned),
        'discovered': discovered,
        'note': 'Paths come from the kagglehub return value on this machine. The loader re-reads that directory and does not assume a cache location.',
    }
    with (destination / 'source.json').open('x', encoding='utf-8') as stream:
        json.dump(payload, stream, indent=2)
    print(json.dumps({'wrote': str(destination / 'source.json'), 'discovered': discovered}, indent=2))
    try:
        result = validate('aptos2019', destination)
    except Exception as exc:
        print(f'FAIL: {type(exc).__name__}: {exc}', file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2))
    return 0

if __name__ == '__main__':
    sys.exit(main())
