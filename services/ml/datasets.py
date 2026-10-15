"""Independent dataset discovery. Never infer DR grades from filenames."""
import csv
import json
from pathlib import Path
from PIL import Image, UnidentifiedImageError
from ml_config import CLASS_LABELS, DATA_ROOT
from safety import dataset_identity, sha256_file

NAMES = ('aptos2019', 'idrid', 'drive', 'messidor2')
MASKS = ('vessel_mask', 'microaneurysms_mask', 'exudates_mask', 'hemorrhages_mask', 'optic_disc_mask')
IMAGE_SUFFIXES = {'.png', '.jpg', '.jpeg', '.tif', '.tiff', '.bmp', '.gif'}
APTOS_PATIENT_NOTE = (
    'Official APTOS 2019 files provide id_code only. That is an image id, not a patient id. '
    'Patient-level separation cannot be verified and is not claimed. '
    'Train and test are separated by image id when both CSVs exist. '
    'The public test.csv has no diagnosis labels.'
)

def local(root, value):
    path = (root / value).resolve()
    if not path.is_relative_to(root.resolve()):
        raise ValueError(f'Dataset path must stay inside {root}: {value}')
    return path

def _norm(value):
    return ' '.join((value or '').strip().lower().replace('_', ' ').split())

def _match_field(fieldnames, options):
    lookup = {_norm(name): name for name in fieldnames}
    for option in options:
        if option in lookup:
            return lookup[option]
    return None

def _read_csv(path):
    with path.open(encoding='utf-8-sig', newline='') as stream:
        reader = csv.DictReader(stream)
        fieldnames = reader.fieldnames or []
        rows = []
        for row in reader:
            rows.append({(key or '').strip(): (value or '').strip() for key, value in row.items()})
    return fieldnames, rows

def _grade(value, source):
    if value not in {str(grade) for grade in CLASS_LABELS}:
        raise ValueError(f'DR grade must be 0–4 in {CLASS_LABELS} order ({source}): {value!r}')
    return int(value)

def _examples(items):
    shown = items[:30]
    extra = f' (+{len(items) - 30} more)' if len(items) > 30 else ''
    return f'{shown}{extra}'

def material_root(root):
    """Use files inside the dataset folder, or the directory kagglehub actually returned."""
    if (root / 'manifest.csv').is_file():
        return root
    for path in root.rglob('*.csv'):
        if 'submission' in path.name.lower():
            continue
        return root
    pointer = root / 'source.json'
    if pointer.is_file():
        try:
            meta = json.loads(pointer.read_text(encoding='utf-8'))
        except json.JSONDecodeError as exc:
            raise ValueError(f'Invalid APTOS source.json: {exc}') from exc
        raw = meta.get('inspectedRoot') or meta.get('kagglehubReturnPath')
        if not raw:
            raise ValueError('APTOS source.json must contain inspectedRoot from kagglehub.competition_download.')
        pointed = Path(raw)
        pointed = (root / pointed).resolve() if not pointed.is_absolute() else pointed.resolve()
        if not pointed.is_dir():
            raise FileNotFoundError(f'APTOS source.json points to a missing directory: {pointed}. Re-run setup_aptos.py.')
        return pointed
    return root

def snapshot(root):
    """Describe the directory that was actually downloaded. Does not assign labels."""
    root = Path(root).resolve()
    csvs, dirs = [], {}
    if not root.is_dir():
        raise FileNotFoundError(f'Dataset folder missing: {root}')
    for path in root.rglob('*'):
        if not path.is_file():
            continue
        if path.suffix.lower() == '.csv':
            with path.open(encoding='utf-8-sig', newline='') as stream:
                header = next(csv.reader(stream), [])
            csvs.append({'path': path.relative_to(root).as_posix(), 'columns': header})
        elif path.suffix.lower() in IMAGE_SUFFIXES:
            key = path.parent.relative_to(root).as_posix()
            entry = dirs.setdefault(key, {'count': 0, 'extensions': {}})
            entry['count'] += 1
            suffix = path.suffix.lower()
            entry['extensions'][suffix] = entry['extensions'].get(suffix, 0) + 1
    return {'csvFiles': csvs, 'imageDirectories': dirs}

def _mask_folder(path):
    folder = path.parent.as_posix().lower()
    return any(word in folder for word in ('microaneurysm', 'haemorrhage', 'hemorrhage', 'exudate', 'optic'))

def _image_index(root):
    index = {}
    for path in root.rglob('*'):
        if not path.is_file() or path.suffix.lower() not in IMAGE_SUFFIXES or _mask_folder(path):
            continue
        resolved = path.resolve()
        if not resolved.is_relative_to(root.resolve()):
            raise ValueError(f'Dataset path must stay inside {root}: {path}')
        index.setdefault(path.stem, []).append(resolved)
    return index

def _resolve_id(index, image_id, split, root):
    matches = index.get(image_id, [])
    if not matches:
        return root / '__missing__' / image_id, False
    if len(matches) == 1:
        return matches[0], True
    hint = 'train' if split == 'train' else 'test'
    preferred = [path for path in matches if hint in path.parent.as_posix().lower()]
    if len(preferred) == 1:
        return preferred[0], True
    raise ValueError(f'Ambiguous image files for {image_id}: {[str(path) for path in matches]}')

def _csv_role(path):
    name = path.name.lower()
    if 'submission' in name:
        return 'ignore'
    if 'test' in name and 'train' not in name:
        return 'test'
    if 'train' in name:
        return 'train'
    return 'other'

def _from_aptos(root):
    labelled, unlabelled = [], []
    for path in sorted(root.rglob('*.csv')):
        role = _csv_role(path)
        if role == 'ignore':
            continue
        fieldnames, rows = _read_csv(path)
        id_field = _match_field(fieldnames, ('id code', 'image id', 'image name', 'id'))
        grade_field = _match_field(fieldnames, ('diagnosis', 'retinopathy grade'))
        patient_field = _match_field(fieldnames, ('patient id',))
        if not id_field:
            continue
        entry = {'path': path, 'rows': rows, 'id_field': id_field, 'grade_field': grade_field, 'patient_field': patient_field, 'role': role}
        if grade_field:
            labelled.append(entry)
        else:
            unlabelled.append(entry)
    train_tables = [entry for entry in labelled if entry['role'] == 'train']
    test_labelled = [entry for entry in labelled if entry['role'] == 'test']
    test_plain = [entry for entry in unlabelled if entry['role'] == 'test']
    if len(train_tables) != 1:
        found = [str(entry['path']) for entry in labelled] or [str(path) for path in root.rglob('*.csv')]
        raise FileNotFoundError(f'Expected one APTOS train CSV with an image id and diagnosis column under {root}. Found: {found}')
    if len(test_labelled) > 1 or len(test_plain) > 1:
        raise ValueError(f'Multiple APTOS test CSVs under {root}. Refusing to guess.')
    train_table = train_tables[0]
    test_table = test_labelled[0] if test_labelled else (test_plain[0] if test_plain else None)
    index = _image_index(root)
    records, seen_ids = [], set()
    def add(table, split):
        for row in table['rows']:
            image_id = row[table['id_field']]
            if not image_id:
                raise ValueError(f'Blank image id in {table["path"]}')
            if image_id in seen_ids:
                raise ValueError(f'Image id appears more than once, including across train and test: {image_id}')
            seen_ids.add(image_id)
            image, found = _resolve_id(index, image_id, split, root)
            record = {'image': image, 'id': image_id, 'split': split, 'resolved': found}
            if table['grade_field']:
                record['grade'] = _grade(row[table['grade_field']], table['path'])
            if table['patient_field'] and row.get(table['patient_field']):
                record['patient_id'] = row[table['patient_field']]
            records.append(record)
    add(train_table, 'train')
    if test_table:
        add(test_table, 'test')
    patient_ids = any('patient_id' in record for record in records)
    info = {
        'patientIdentifier': 'patient_id column' if patient_ids else APTOS_PATIENT_NOTE,
        'testLabels': 'present' if test_table and test_table['grade_field'] else 'unavailable' if test_table else 'no test csv',
        'labelSource': 'shared/dr-grades.json',
        'searchedRoot': str(root),
    }
    return records, info

def _mask_indexes(root):
    groups = {key: [] for key in MASKS}
    exudate_dirs = set()
    for path in root.rglob('*'):
        if not path.is_file() or path.suffix.lower() not in IMAGE_SUFFIXES:
            continue
        folder = path.parent.as_posix().lower()
        if 'microaneurysm' in folder:
            groups['microaneurysms_mask'].append(path.resolve())
        elif 'haemorrhage' in folder or 'hemorrhage' in folder:
            groups['hemorrhages_mask'].append(path.resolve())
        elif 'optic' in folder and 'disc' in folder:
            groups['optic_disc_mask'].append(path.resolve())
        elif 'exudate' in folder:
            exudate_dirs.add(path.parent.resolve())
    hard = [path for path in exudate_dirs if 'hard' in path.as_posix().lower()]
    soft = [path for path in exudate_dirs if 'soft' in path.as_posix().lower()]
    note = None
    if hard and soft:
        note = 'Hard and soft exudate folders both exist. They are not merged into exudates_mask.'
    elif len(exudate_dirs) == 1:
        groups['exudates_mask'] = [path.resolve() for path in next(iter(exudate_dirs)).rglob('*') if path.is_file() and path.suffix.lower() in IMAGE_SUFFIXES]
    elif len(exudate_dirs) > 1:
        note = 'Multiple exudate folders were found. exudates_mask was not assigned.'
    return groups, note

def _match_mask(files, image_id, split=None):
    exact = [path for path in files if path.stem == image_id]
    prefixed = [path for path in files if path.stem.startswith(image_id + '_')]
    matches = exact or prefixed
    if split and len(matches) > 1:
        hint = 'training' if split == 'train' else 'testing'
        preferred = [path for path in matches if hint in path.as_posix().lower()]
        if len(preferred) == 1:
            matches = preferred
    if len(matches) > 1:
        raise ValueError(f'Ambiguous masks for {image_id}: {matches}')
    return matches[0] if matches else None


def _grading_images(csv_path, split):
    hint = 'training' if split == 'train' else 'testing'
    for parent in csv_path.parents:
        images = parent.parent / '1. Original Images' if 'groundtruth' in parent.name.lower() or parent.name.lower().startswith('2.') else parent / '1. Original Images'
        if not images.is_dir():
            continue
        folders = [path for path in images.iterdir() if path.is_dir() and hint in path.name.lower()]
        if len(folders) == 1:
            return folders[0]
        if len(folders) > 1:
            raise ValueError(f'Multiple IDRiD {split} image folders under {images}')
    return None

def _from_idrid(root):
    tables = []
    for path in sorted(root.rglob('*.csv')):
        if 'submission' in path.name.lower():
            continue
        fieldnames, rows = _read_csv(path)
        grade_field = _match_field(fieldnames, ('retinopathy grade', 'diagnosis'))
        id_field = _match_field(fieldnames, ('image name', 'image id', 'id code', 'id'))
        if grade_field and id_field:
            tables.append((path, rows, id_field, grade_field, _match_field(fieldnames, ('patient id',))))
    if not tables:
        raise FileNotFoundError(
            f'{root / "manifest.csv"} required, or a grading CSV with an image-name column and a retinopathy grade column. '
            'Macular-edema risk is not a DR grade. See data/README.md.'
        )
    masks, exudate_note = _mask_indexes(root)
    records, seen = [], set()
    for path, rows, id_field, grade_field, patient_field in tables:
        name = path.name.lower()
        if 'test' in name and 'train' not in name:
            split = 'test'
        elif 'train' in name:
            split = 'train'
        else:
            folder = path.as_posix().lower()
            split = 'test' if 'test' in folder and 'train' not in folder else 'train'
        images = _grading_images(path, split)
        index = None if images else _image_index(root)
        for row in rows:
            image_id = Path(row[id_field].strip()).stem
            if not image_id:
                raise ValueError(f'Blank image id in {path}')
            key = (split, image_id)
            if key in seen:
                raise ValueError(f'Duplicate image id in {split}: {image_id}')
            seen.add(key)
            if images:
                matches = [item for item in images.iterdir() if item.is_file() and item.stem == image_id and item.suffix.lower() in IMAGE_SUFFIXES]
                image = matches[0] if len(matches) == 1 else images / f'{image_id}.jpg'
                if len(matches) > 1:
                    raise ValueError(f'Ambiguous IDRiD files for {image_id}: {matches}')
            else:
                image, _found = _resolve_id(index, image_id, split, root)
            record = {'image': image, 'id': image_id, 'split': split, 'grade': _grade(row[grade_field], path)}
            if patient_field and row.get(patient_field):
                record['patient_id'] = row[patient_field]
            for mask_key, files in masks.items():
                match = _match_mask(files, image_id, split)
                if match:
                    record[mask_key] = match
            records.append(record)
    reused = {}
    for record in records:
        reused.setdefault(record['id'], set()).add(record['split'])
    collisions = {image_id for image_id, splits in reused.items() if len(splits) > 1}
    for record in records:
        if record['id'] in collisions:
            record['id'] = f"{record['split']}:{record['id']}"
    info = {
        'patientIdentifier': 'patient_id column' if any('patient_id' in record for record in records) else 'No patient id column in the IDRiD grading CSV. Image names are not patient ids.',
        'exudateAnnotations': exudate_note or 'Exudate masks are attached only when one unambiguous file exists for that image.',
        'labelSource': 'shared/dr-grades.json',
        'searchedRoot': str(root),
        'reusedImageNumbers': 'Official IDRiD training and testing folders both number images from IDRiD_001. Those files are different. Colliding names are stored as split:name.' if collisions else 'none',
    }
    return records, info

def _from_drive(root):
    base = root / 'DRIVE' if (root / 'DRIVE').is_dir() else root
    records = []
    for split in ('training', 'test'):
        images = base / split / 'images'
        if not images.is_dir():
            continue
        for path in sorted(images.glob('*.tif')):
            prefix = path.name.split('_')[0]
            record = {'image': path.resolve(), 'id': f'{split}:{prefix}', 'split': split}
            mask = base / split / '1st_manual' / f'{prefix}_manual1.gif'
            if mask.is_file():
                record['vessel_mask'] = mask.resolve()
            records.append(record)
    manuals = sum('vessel_mask' in record for record in records)
    return records, {'patientIdentifier': 'DRIVE does not provide a patient id in this layout. Splits follow the official training and test folders.', 'labelSource': 'vessel masks only; not DR grades', 'searchedRoot': str(base), 'vesselManuals': manuals, 'testManuals': 'Official DRIVE test vessel manuals are absent in this copy.' if any(record['split'] == 'test' and 'vessel_mask' not in record for record in records) else 'present'}

def _from_manifest(root):
    records = []
    with (root / 'manifest.csv').open(encoding='utf-8-sig', newline='') as stream:
        reader = csv.DictReader(stream)
        if not {'image', 'split'} <= set(reader.fieldnames or []):
            raise ValueError('manifest.csv requires image,split columns')
        for row in reader:
            if not row['image'] or not row['split']:
                raise ValueError('Every image requires a path and explicit split')
            record = {'image': local(root, row['image']), 'split': row['split'].strip()}
            if row.get('id_code', '').strip():
                record['id'] = row['id_code'].strip()
            if row.get('patient_id', '').strip():
                record['patient_id'] = row['patient_id'].strip()
            if row.get('grade', '').strip():
                record['grade'] = _grade(row['grade'].strip(), root / 'manifest.csv')
            for key in MASKS:
                if row.get(key):
                    record[key] = local(root, row[key])
            if 'grade' not in record and not any(key in record for key in MASKS):
                raise ValueError('Each manifest row requires a grade or an annotated mask; unlabelled images cannot be validated')
            records.append(record)
    return records

def collect(name, root=None):
    if name not in NAMES:
        raise ValueError(f'Choose one of {NAMES}')
    root = Path(root) if root else DATA_ROOT / name
    if not root.is_dir():
        raise FileNotFoundError(f'Dataset folder missing: {root}')
    if (root / 'manifest.csv').is_file():
        note = {
            'aptos2019': APTOS_PATIENT_NOTE,
            'idrid': 'Manifest grades must already use shared/dr-grades.json. Macular edema is not a DR grade.',
            'drive': 'DRIVE manifest masks are vessel supervision, never five-class DR labels.',
            'messidor2': 'Official Messidor-2 images do not include DR grades. Manifest grades must cite a real label source. Use split external for held-out validation; training refuses that split.',
        }[name]
        return _from_manifest(root), {'patientIdentifier': note, 'labelSource': 'manifest.csv', 'searchedRoot': str(root.resolve())}
    if name == 'aptos2019':
        return _from_aptos(material_root(root))
    if name == 'idrid':
        return _from_idrid(root)
    if name == 'drive':
        return _from_drive(root)
    raise FileNotFoundError(
        f'{root / "manifest.csv"} required. Official Messidor-2 images do not include DR grades. '
        'Provide image,split,grade from a documented label source and use split external. See data/README.md.'
    )

def discover(name, root=None):
    records, _info = collect(name, root)
    yield from records

def validate(name, root=None):
    records, info = collect(name, root)
    if not records:
        raise ValueError("Dataset is empty")
    content_splits = {}
    duplicate_content = 0
    count = 0
    seen = set()
    seen_ids = {}
    patients = {}
    grades = {grade: 0 for grade in CLASS_LABELS}
    labelled = 0
    missing, corrupt = [], []
    coverage = {key: 0 for key in MASKS}
    extensions = set()
    for record in records:
        path = record['image']
        if record.get('split') not in {'train', 'training', 'validation', 'val', 'test', 'external'}:
            raise ValueError(f"Unknown split: {record.get('split')}")
        if 'grade' in record and (type(record['grade']) is not int or record['grade'] not in CLASS_LABELS):
            raise ValueError('Unexpected class')
        image_id = record.get('id')
        if image_id:
            if image_id in seen_ids:
                raise ValueError(f'Image id appears in multiple splits: {image_id}')
            seen_ids[image_id] = record['split']
        resolved = path.resolve() if path.exists() else path
        if resolved in seen:
            raise ValueError(f'Duplicate image / possible split leakage: {path}')
        seen.add(resolved)
        patient = record.get('patient_id')
        if patient:
            if patient in patients and patients[patient] != record['split']:
                raise ValueError(f'Patient occurs in multiple splits: {patient}')
            patients[patient] = record['split']
        if not path.is_file():
            missing.append(str(path))
            continue
        try:
            with Image.open(path) as image:
                image.load()
                size = image.size
        except (UnidentifiedImageError, OSError, Image.DecompressionBombError, ValueError) as exc:
            corrupt.append(f'{path}: {exc}')
            continue
        content_hash = sha256_file(path)
        if content_hash in content_splits:
            duplicate_content += 1
            previous = content_splits[content_hash]
            if previous['split'] != record['split']:
                # APTOS public test can reuse train bytes without grades. That is not
                # labelled leakage. Fail only when both sides carry a DR grade.
                if previous['labelled'] and 'grade' in record:
                    raise ValueError(f'Duplicate labelled image content across splits: {path}')
        else:
            content_splits[content_hash] = {'split': record['split'], 'labelled': 'grade' in record}
        extensions.add(path.suffix.lower())
        for key in MASKS:
            if key not in record:
                continue
            mask_path = record[key]
            if not mask_path.is_file():
                missing.append(str(mask_path))
                continue
            try:
                with Image.open(mask_path) as mask:
                    mask.load()
                    if mask.size != size:
                        raise ValueError(f'Mask/image size mismatch: {mask_path}')
            except ValueError:
                raise
            except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as exc:
                corrupt.append(f'{mask_path}: {exc}')
                continue
            coverage[key] += 1
        if 'grade' in record:
            grades[record['grade']] += 1
            labelled += 1
        count += 1
    problems = []
    if missing:
        problems.append(f'missing ({len(missing)}): {_examples(missing)}')
    if corrupt:
        problems.append(f'corrupt ({len(corrupt)}): {_examples(corrupt)}')
    if problems:
        raise ValueError('Dataset validation failed; nothing was skipped. ' + ' '.join(problems))
    if name == 'drive':
        training = [record for record in records if record['split'] == 'training']
        if not training or coverage['vessel_mask'] < len(training):
            raise ValueError(f'No complete DRIVE training image/mask pairs discovered in {name}')
    elif not labelled:
        raise ValueError(f'No labelled images discovered in {name}')
    result = {
        'dataset': name,
        'imagesChecked': count,
        'labelledImages': labelled,
        'unlabelledImages': count - labelled,
        'status': 'PASS',
        'identity': dataset_identity(records, name),
        'duplicateContentWithinSplit': duplicate_content,
        'contentCheck': 'Exact file bytes; re-encoded or near-duplicate images are not detected.',
        'duplicateIds': 0,
        'trainTestOverlap': 0,
        'classDistribution': {str(grade): {'name': CLASS_LABELS[grade], 'count': grades[grade]} for grade in CLASS_LABELS} if labelled else None,
        'maskCoverage': {key: value for key, value in coverage.items() if value},
        'imageExtensions': sorted(extensions),
        'patientsChecked': len(patients),
        'patientLevelSeparation': 'PASS' if patients and all(record.get('patient_id') for record in records) else 'PARTIAL_IDENTIFIERS' if patients else 'unavailable',
    }
    result.update(info)
    return result

def presence():
    """File presence only. Does not decode images or claim a loaded model."""
    assets = {
        'aptos': 'MISSING',
        'drModel': 'MISSING',
        'vesselModel': 'MISSING',
        'lesionModel': 'MISSING',
    }
    from ml_config import LESION_MODEL_PATH, MODEL_PATH, VESSEL_MODEL_PATH
    assets['drModel'] = 'AVAILABLE' if Path(MODEL_PATH).is_file() else 'MISSING'
    assets['vesselModel'] = 'AVAILABLE' if VESSEL_MODEL_PATH.is_file() else 'MISSING'
    assets['lesionModel'] = 'AVAILABLE' if LESION_MODEL_PATH.is_file() else 'MISSING'
    try:
        for root in (DATA_ROOT / 'aptos2019', DATA_ROOT / 'aptos2019-blindness-detection'):
            if not root.is_dir():
                continue
            records, _info = collect('aptos2019', root)
            if records and all(record['image'].is_file() for record in records) and any('grade' in record for record in records):
                assets['aptos'] = 'AVAILABLE'
                break
    except (OSError, ValueError, FileNotFoundError, json.JSONDecodeError, KeyError, Image.DecompressionBombError):
        assets['aptos'] = 'MISSING'
    return assets
