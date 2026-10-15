"""Lightweight asset checks; no downloading, training or evaluation claims."""
import argparse
import importlib.util
import json
import sys
from pathlib import Path
from ml_config import MODEL_PATH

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
            from inference import get_inference_engine
            from PIL import Image
            from gradcam import explain
            from safety import finite
            engine = get_inference_engine()
            result = engine.predict(args.sample.read_bytes())
            with Image.open(args.sample) as image:
                tensor = engine.transform(image.convert('RGB')).unsqueeze(0).to(engine.device)
            _, _, cam = explain(engine.model, tensor)
            finite(cam, 'Grad-CAM', shape=(None, None), probability=True)
            result = {key: result[key] for key in ('predictedClass', 'modelVersion', 'checkpointSha256')}
            result['status'] = 'PASS'
        print(json.dumps(result, indent=2))
        return 0
    except Exception as exc:
        print(f'FAIL: {type(exc).__name__}: {exc}', file=sys.stderr)
        return 1

if __name__ == '__main__':
    sys.exit(main())
