"""Bounded real-data engineering audit, not a benchmark or training run.

Select five images per grade from the existing image holdout, then exercise five
workflow categories. Saves locally ignored images and results; never edits weights.
"""
import base64
import io
import json
import sys
import time
from pathlib import Path
import numpy as np
import torch
from PIL import Image
from fastapi.testclient import TestClient
from app import app
from config import PROJECT_DIR
from datasets import collect
from evaluate import classification
from inference import get_inference_engine
from quality import assess
from train import assign_holdout

def main():
    torch.set_num_threads(2)
    destination = PROJECT_DIR / 'docs/audit-assets'
    destination.mkdir(parents=True, exist_ok=True)
    if (destination/'case-results.json').exists():
        raise FileExistsError('Existing audit evidence retained. Archive it to a new directory before another run.')
    records, _ = collect('aptos2019', PROJECT_DIR / 'data/aptos2019-blindness-detection')
    labelled = [r for r in records if 'grade' in r and r['split']=='train']
    _, holdout = assign_holdout(labelled, .2)
    selected = [r for g in range(5) for r in sorted(holdout, key=lambda r:str(r['image'])) if r['grade']==g]
    selected = [r for g in range(5) for r in [x for x in selected if x['grade']==g][:5]]
    engine = get_inference_engine()
    scored, rejected = [], []
    for record in selected:
        with Image.open(record['image']) as source: quality = assess(source.convert('RGB'))
        common = {'image':str(record['image']), 'truth':record['grade'], 'quality':quality}
        if quality['status']=='UNGRADABLE': rejected.append(common); continue
        prediction = engine.predict(record['image'].read_bytes())
        scored.append({**common, 'predicted':prediction['predictedClass'], 'confidence':prediction['confidence'], 'referableProbability':prediction['referableProbability'], 'probabilities':prediction['classProbabilities']})
    choices = {
        'non_referable':next((r for r in scored if r['truth']<2 and r['predicted']<2 and r['quality']['status']=='GOOD'), None),
        'referable':next((r for r in scored if r['truth']>=2 and r['predicted']>=2), None),
        'poor_quality':next(iter(rejected), None),
        'uncertain':min(scored,key=lambda r:r['confidence']) if scored else None,
        'difficult':next(iter(sorted([r for r in scored if r['truth']!=r['predicted']],key=lambda r:-r['confidence'])),None),
    }
    # Search for a NATURAL poor-quality example if the 25-image slice has none.
    if choices['poor_quality'] is None:
        for record in holdout[:150]:
            with Image.open(record['image']) as source: quality=assess(source.convert('RGB'))
            if quality['status']=='UNGRADABLE':
                choices['poor_quality']={'image':str(record['image']),'truth':record['grade'],'quality':quality}; break
    cases=[]
    with TestClient(app) as client:
        for category, row in choices.items():
            if row is None: cases.append({'category':category,'status':'NOT FOUND in bounded search'}); continue
            path=Path(row['image']); started=time.perf_counter()
            response=client.post('/predict',files={'file':(path.name,path.read_bytes(),'image/png')})
            payload=response.json(); elapsed=time.perf_counter()-started
            with Image.open(path) as source:
                original=source.convert('RGB'); original.thumbnail((700,700)); original.save(destination/f'{category}-original.png')
            if response.status_code==200:
                heat=Image.open(io.BytesIO(base64.b64decode(payload['attention'].split(',',1)[1]))).convert('RGBA').resize(original.size)
                Image.alpha_composite(original.convert('RGBA'),heat).save(destination/f'{category}-overlay.png')
                # Stability of class probabilities under horizontal flip; diagnostic only.
                flipped=io.BytesIO()
                with Image.open(path) as source: source.transpose(Image.Transpose.FLIP_LEFT_RIGHT).save(flipped,format='PNG')
                flip=engine.predict(flipped.getvalue())
                payload['flipDiagnostic']={'predictedClass':flip['predictedClass'],'referableProbability':flip['referableProbability']}
                payload.pop('attention',None); payload['explainability'].pop('attention',None)
                for module in ('vessels','lesions'):
                    masks=payload[module].pop('masks',{})
                    payload[module]['positiveFractions']={}
                    for name, data in masks.items():
                        with Image.open(io.BytesIO(base64.b64decode(data.split(',',1)[1]))) as mask:
                            payload[module]['positiveFractions'][name]=float((np.asarray(mask)>0).mean())
                payload['landmarks'].pop('opticDiscMask',None)
            cases.append({'category':category,'image':path.name,'truth':row['truth'],'httpStatus':response.status_code,'seconds':elapsed,'result':payload,'failureCause':'Not established','humanReview':'Required; not performed in automated audit'})
            print(category,response.status_code,round(elapsed,2),flush=True)
    report={'selection':'Five images per grade, sorted image IDs, from existing image-level holdout. Biased engineering sample, not benchmark performance.', 'modelVersion':engine.model_version,'screened':len(selected),'accepted':len(scored),'rejected':rejected,'sampleMetrics':classification(scored),'cases':cases,'patientLevelSeparation':False,'clinicallyValidated':False}
    target=destination/'case-results.json'
    with target.open('x',encoding='utf-8') as stream: json.dump(report,stream,indent=2)
    print(target)

if __name__=='__main__': main()
