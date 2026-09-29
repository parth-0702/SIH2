# Local research datasets

No datasets, credentials, or trained models are included or automatically downloaded.
Use a separate folder per dataset: aptos2019, idrid, drive, messidor2. DATA_ROOT can override this location.

The loader supports APTOS CSV/image layouts, IDRiD grading layouts and DRIVE vessel masks.
For a custom labelled layout, provide manifest.csv with image,split,grade columns, optional
id_code and patient_id, and optional vessel_mask, microaneurysms_mask, hemorrhages_mask,
exudates_mask, optic_disc_mask paths. Paths must remain inside the dataset directory.
Use train, validation, test or external splits (training/val aliases are accepted by validation;
classifier training selects train only). Grades are integer 0-4 in shared/dr-grades.json order.
Unlabelled APTOS official test images are inventoried, never assigned invented grades.

Run python services/ml/validate.py dataset idrid --root <folder> before training.
Validation checks decoding, dimensions, labels, IDs, paths, patient split overlap where IDs
exist, and exact-byte duplicates across splits. It records a SHA-256 membership manifest.
Same-split duplicate bytes are reported. Re-encoded/near-duplicate images are not detected.
Missing patient IDs are reported; names and image IDs do not prove patient independence.
Missing annotations are unavailable, not negative masks. A manifest's label source must
be established by the researcher; the software cannot verify whether its labels are true.

APTOS acquisition is an explicit separate action using setup_aptos.py --download.
It requires the optional download dependencies, user-provided Kaggle authentication and
acceptance of dataset terms. No credentials are stored in this repository. The downloader
refuses to overwrite an existing source.json. Data files remain ignored by Git.
