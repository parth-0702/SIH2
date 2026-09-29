"""Lightweight asset checks; no downloading, training or evaluation claims."""
import argparse
import importlib.util
import json
import sys
from pathlib import Path
from config import MODEL_PATH

def main():
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest='command', required=True)
    model = commands.add_parser('model')
    model.add_argument('--sample', required=True, type=Path)
    data = commands.add_parser('dataset')
    data.add_argument('name', choices=['aptos2019', 'idrid', 'drive', 'messidor2'])
    data.add_argument('--root', type=Path)
    commands.add_parser('status')
    args = parser.parse_args()
    try:
        if args.command == 'status':
            from datasets import presence
            result = presence()
        elif args.command == 'dataset':
            from datasets import validate
            result = validate(args.name, args.root)
        else:
            missing = [name for name in ('torch', 'torchvision', 'PIL', 'numpy', 'fastapi', 'multipart') if importlib.util.find_spec(name) is None]
            if missing: raise RuntimeError('Missing dependencies: ' + ', '.join(missing))
            if not Path(MODEL_PATH).is_file(): raise FileNotFoundError(f'Model checkpoint missing: {MODEL_PATH}')
            from app import predict
            from starlette.datastructures import UploadFile, Headers
            from fastapi.responses import JSONResponse
            import mimetypes
            with args.sample.open('rb') as stream:
                result = predict(UploadFile(stream, filename=args.sample.name, headers=Headers({'content-type': mimetypes.guess_type(args.sample.name)[0] or 'application/octet-stream'})))
            if isinstance(result, JSONResponse): raise RuntimeError(result.body.decode())
            assert result['predictedClass'] in range(5)
            assert abs(sum(result['classProbabilities'].values()) - 1) < 1e-5
            assert result['attention'].startswith('data:image/png;base64,')
            failures = [key for key in ('vessels', 'lesions') if result[key]['status'] == 'error']
            if failures: raise RuntimeError(f'Installed optional models failed: {failures}')
            result = {key: result[key] for key in ('predictedClass', 'modelVersion', 'imageQuality', 'processingStatus')}
            result['status'] = 'PASS'
        print(json.dumps(result, indent=2))
        return 0
    except Exception as exc:
        print(f'FAIL: {type(exc).__name__}: {exc}', file=sys.stderr)
        return 1

if __name__ == '__main__':
    sys.exit(main())
