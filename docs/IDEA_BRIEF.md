# Parchi: idea brief

**Team:** Tebriwal Labs (solo) · **Competition ID:** AWS-53OAD18596AF
**Live:** https://main.d2uyqjml2jo8ys.amplifyapp.com

## The problem

Most Indian families pay for medicine out of their own pocket, and medicines are the single biggest slice of that spend. The government already has a fix: Pradhan Mantri Bhartiya Janaushadhi Pariyojana (PMBJP) sells generics with the same salt and strength at one fixed MRP across 21,000+ Jan Aushadhi Kendras. PMBJP says these cost 50 to 90 percent less than branded medicine.

People still don't switch, because the gap is information, not supply:

1. A prescription says "Pan D" or "Augmentin 625". Nobody knows that means pantoprazole 40 mg plus domperidone 30 mg, or amoxycillin 500 mg plus clavulanic acid 125 mg.
2. Even if they know the salt, finding the exact Jan Aushadhi product (same strength, same combo, same form) in a 2,000 item PDF is not happening at a chemist counter.
3. Handwritten dosing like "1-0-1 PC x 5 days" is hard to read, and harder if you read Kannada or Tamil better than English.
4. Nobody knows where the nearest Kendra is.

## The solution

Parchi (पर्ची, the word for a prescription slip) turns one photo into a decision:

1. **Snap** a prescription (handwriting works), a chemist bill or a medicine strip.
2. **Read:** Amazon Textract pulls the text. Amazon Comprehend Medical tags each medicine with strength, dose, frequency and duration. A curated table maps common Indian brands to salts.
3. **Match:** a deterministic matcher finds the Jan Aushadhi product with the same salts, strengths and form. A different strength or an extra salt is never called an exact match.
4. **Save:** if the bill or strip shows a price, Parchi works out the saving for the full course. On the sample chemist bill it is ₹815 out of ₹1,091, 75 percent.
5. **Understand:** the dose schedule is written in 10 Indian languages with Amazon Translate and read aloud in Hindi or English with Amazon Polly.
6. **Go:** the nearest Kendras by pincode or GPS, with directions and a call button, from a DynamoDB geohash index of 21,868 stores.

## Who it is for

Elderly patients on monthly BP and diabetes medicine, families buying a 5 day antibiotic course, ASHA and NGO workers helping people who can't read the strip, and anyone who wants the same medicine for less.

## Why it is safe to trust

- The matcher is plain code, not a chatbot. Every match shows its badge (exact, close, not on list) and the PMBJP drug code so a pharmacist can verify it.
- Photos are processed in memory and never stored. Patient names and phone numbers are dropped before anything is saved. Share links expire in 7 days through DynamoDB TTL.
- The app always says to check with a doctor or pharmacist before switching.

## What is next

Kendra stock levels if PMBJP opens an API, WhatsApp intake for people without a smartphone browser, Kannada and Tamil voice when Polly adds them, and a refill reminder for chronic medicines.
