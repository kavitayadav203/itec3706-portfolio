# Release 1 data

All people, addresses and project records are synthetic. Import the supplied IDs and relationships without changing them. There are ten profiles, eight published and two unpublished, five allowed skills, and six shared project records. Public projects must omit unpublished contributors' identities and profile links. Evidence URLs are harmless placeholders: displaying the supplied link is sufficient; fetching an external page is not required. Email addresses use a non-deliverable domain; inspect the generated email draft or link and do not send mail.

Each JSON file is a list of records. A profile's `skill_ids` reference skills; project contributors reference profile IDs. A profile's associated projects are the projects whose contributor lists contain that profile ID. The `published` boolean is a visibility boundary enforced by the backend. Importing private records does not authorize sending them to the public browser and hiding them with CSS.

Seed these records once. Restarting or redeploying must reuse stored data rather than recreate a fresh database. This package contains data only; create the application in your own repository. No additional real-person data is required.
