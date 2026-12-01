# Firebase

| Path | Content |
| --- | --- |
| `firestore.rules` | Security Rules for every client of the project's Firestore |
| `firebase.json` | Firebase CLI configuration for deploying the Rules |
| `rules-tests/` | The Rules on the Firestore emulator (`npm test`, Node 24 and Java 21; CI: `.github/workflows/firebase-rules-ci.yml`) |
| `export_schema.py` | Writes the live database's structure to `../docs/firestore_schema.json` (needs `serviceAccountKey.json` in the working directory) |

Test, then deploy from this folder:

```powershell
cd rules-tests; npm ci; npm test; cd ..
firebase deploy --only firestore:rules --project private-class-vision
```

The web backend uses the Admin SDK and is not bound by these Rules. Camera AI has no Firebase access.
