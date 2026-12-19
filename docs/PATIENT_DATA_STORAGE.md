# R4.4 patient identity at rest

A screening has a random case ID used in GridFS filenames and metadata. The uploaded filename is never written to GridFS for new captures. The `cases` document retains the pseudonymous screening ID, age, diabetes duration, clinical fields and an opaque `identity_ref`. The `case_identities` collection holds the protected name, phone, email and location as an AES-256-GCM payload bound to the case ID and record reference. Existing ownership checks run before authorized reads. Case responses do not carry the encrypted record reference or exact geocoding fields.

The patient login index stores a keyed digest of the normalized email. Account names and email, invitation addresses, and status mail addresses and bodies are encrypted at rest. Status mail failures record the exception type. This preserves login, invitation, unsubscribe and delivery behavior without keeping plaintext email copies in the outbox.

Offline captures store identifying form fields, location tokens and filenames in an encrypted IndexedDB payload. Image blobs use the queue’s random ID and have no stored filename. The browser keeps a non-extractable Web Crypto key in a separate object store for offline reload and retry. A device or browser profile with active access to the app can still use that key. Previously queued captures upgrade when the owning health worker opens the queue in the updated app.

## Deploy and migrate

1. Generate a dedicated key with `python -c "import secrets; print(secrets.token_urlsafe(32))"` in a trusted shell. Set the result as `PATIENT_DATA_KEY` in the backend environment. Keep the same key across processes and restarts and retain its backup separately from database backups. A login secret change does not change the encryption key.
2. For an existing deployment, pause staff writes, snapshot the database, and run the dry run using the target environment. It prints collection counts without copying patient data to the output.

   ```powershell
   python services/backend/migrate_patient_identity.py
   ```

3. After verifying the reported database, apply and recheck.

   ```powershell
   python services/backend/migrate_patient_identity.py --apply-to netrascreen
   python services/backend/migrate_patient_identity.py
   ```

   Replace `netrascreen` with the exact configured database name. The second dry run should show zero remaining legacy records. Future writes use encrypted storage. Protect earlier backups and server/mail logs separately because they were created before this change.

The development entry point and `Team-Demo.cmd` initialize a local key under `.netra/` when no environment key is configured. The migration preserves existing case IDs, photos, and links. Submitted retinal image bytes are preserved, so use de-identified source files with device metadata removed for the pilot and demo.

When several developers connect to the same shared MongoDB database, configure the same `PATIENT_DATA_KEY` in each ignored `services/backend/.env` before submitting screenings. Share that key privately. Independently generated local keys cannot decrypt one another's records. If an identity cannot be authenticated, staff queues keep the case visible with an unavailable-identity warning while access to its details remains blocked. Recover the original key from the submitting backend or its backup before attempting to restore the affected data.

## Verify

- [The live MongoDB integration](../tests/mongo_integration_test.py) checks case fields, ciphertext, case-ID-only GridFS metadata, authorized image access, notification storage, and contact changes.
- [The migration tests](../tests/patient_identity_test.py) cover repeatability, the encrypted account and delivery copies, stale writes, and unavailable or mismatched encryption keys.
- [The browser test](../tests/offline-capture-browser.cjs) inspects the stored IndexedDB record, upgrades a legacy record and verifies it can still sync after a reload and a failed first attempt.
