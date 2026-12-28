"""Generate a synthetic Indian SMS/WhatsApp dataset (English + Hinglish).

Every message comes from a *template*. Each template has an id, and the
train/test split is done by template id, so the model is always tested on
phrasings it never saw. That keeps the reported numbers honest.

Usage:
    python data/generate_india.py --n 6000 --out data/processed/india.csv
"""
from __future__ import annotations

import argparse
import csv
import random
import string
from pathlib import Path

# ---------------------------------------------------------------- slot values
BANKS = ["SBI", "HDFC", "ICICI", "Axis Bank", "PNB", "Kotak", "Bank of Baroda", "Canara Bank"]
APPS = ["Paytm", "PhonePe", "GPay", "BHIM", "Amazon Pay"]
COURIERS = ["India Post", "FedEx", "DTDC", "Blue Dart", "Delhivery"]
NAMES = ["Rahul", "Priya", "Amit", "Neha", "Rohit", "Sneha", "Vikas", "Pooja", "Arjun", "Kavya"]
CITIES = ["Delhi", "Mumbai", "Pune", "Jaipur", "Lucknow", "Bengaluru", "Kolkata", "Indore"]
SHADY_TLDS = [".xyz", ".top", ".in.net", ".online", ".click", ".site", ".info"]
REAL_DOMAINS = ["sbi.co.in", "hdfcbank.com", "amazon.in", "flipkart.com", "irctc.co.in", "indiapost.gov.in"]


def amt(lo=500, hi=50000):
    return f"{random.choice(['Rs', 'Rs.', 'INR', '₹'])}{random.choice(['', ' '])}{random.randint(lo, hi):,}"


def phone():
    return random.choice(["+91", "", "0"]) + random.choice("6789") + "".join(random.choices(string.digits, k=9))


def shady_link():
    word = random.choice(["kyc-update", "sbi-verify", "refund-claim", "gift-win", "pay-secure",
                          "bonus-now", "parcel-track", "loan-fast", "bill-pay", "reward-pt"])
    tail = "".join(random.choices(string.ascii_lowercase + string.digits, k=4))
    return random.choice(["http://", "https://", "", "www."]) + f"{word}-{tail}{random.choice(SHADY_TLDS)}"


def short_link():
    code = "".join(random.choices(string.ascii_letters + string.digits, k=6))
    return random.choice(["bit.ly/", "tinyurl.com/", "cutt.ly/", "rb.gy/"]) + code


def acct():
    return "XX" + "".join(random.choices(string.digits, k=4))


def upi_id():
    return random.choice(NAMES).lower() + str(random.randint(10, 999)) + random.choice(["@ybl", "@paytm", "@okaxis", "@upi"])


def otp():
    return "".join(random.choices(string.digits, k=6))


def fill(t: str) -> str:
    return t.format(
        bank=random.choice(BANKS), app=random.choice(APPS), courier=random.choice(COURIERS),
        name=random.choice(NAMES), city=random.choice(CITIES), amt=amt(), small=amt(49, 999),
        big=amt(100000, 2500000), link=random.choice([shady_link(), short_link()]),
        phone=phone(), acct=acct(), upi=upi_id(), otp=otp(), real=random.choice(REAL_DOMAINS),
        hrs=random.choice([2, 6, 12, 24]), date=f"{random.randint(1, 28)}/{random.randint(1, 12)}",
    )


# ------------------------------------------------------------------ templates
# (category, template). Category "safe" = legitimate message.
SCAM = {
    "kyc_bank": [
        "Attention: {bank} debit card will be blocked tomorrow. Link Aadhaar now {link}",
        "{bank} reward points worth {small} expiring today. Redeem by verifying card details {link}",
        "Bank ka KYC pending hai sir, YONO app band ho jayega, is link se PAN update karo {link}",
        "Dear customer your {bank} account will be blocked today. Update KYC immediately: {link}",
        "{bank} ALERT: Your PAN is not linked. Account suspended in {hrs} hrs. Click {link} to verify",
        "Pyare grahak, aapka {bank} account band ho jayega. KYC update karein abhi {link}",
        "Your {bank} netbanking is DEACTIVATED due to incomplete KYC. Call {phone} now",
        "Aapka KYC expire ho gaya hai. {bank} account freeze hone se bachane ke liye {link} pe jaye",
        "Final notice: {bank} a/c {acct} will be closed. Re-verify Aadhaar at {link}",
    ],
    "upi_refund": [
        "Payment of {amt} is waiting for you. Tap Pay and enter UPI PIN to receive in your bank",
        "Mam OLX pe aapka sofa le raha hu, advance {amt} bhejne ke liye QR scan karke PIN daal do",
        "You have received {amt} refund from {app}. Enter UPI PIN to accept the payment request",
        "Congrats! {amt} cashback credited. Approve the collect request from {upi} to receive",
        "Bhai galti se {amt} aapke {app} pe bhej diye, please wapas kar do {upi} pe. urgent hai",
        "Sir I sent {amt} by mistake to your number, kindly return to {upi}, my mother is in hospital",
        "{app}: Pending refund {amt}. Scan QR and enter PIN to receive money in your account",
        "Aapko {amt} receive karne ke liye apna UPI PIN daaliye. Request expire in 10 min",
    ],
    "lottery_prize": [
        "Your mobile number has been selected for Tata Safari gift. Registration {small} pay karke claim kare {phone}",
        "Lucky customer! Spin and win {big}. Only today. Claim reward {link}",
        "Congratulations! Your number won {big} in KBC Lucky Draw. Call {phone} to claim. Pay {small} processing fee",
        "You have WON an iPhone 16 in {app} anniversary contest! Claim now {link}",
        "Badhai ho! Aapka mobile number {big} lottery jeeta hai. Claim ke liye {phone} pe WhatsApp kare",
        "Jio lucky winner: {big} cash prize. Send your bank details to claim before {date}",
        "Dear winner, you got {big} from Amazon spin wheel. GST {small} pay karo aur prize lo {link}",
    ],
    "job_task": [
        "Sir/Mam simple online kaam hai, Instagram reels like karo aur {small} per task kamao. Reply karo",
        "Earn {small} per task by rating movies. Paid instantly. Message {phone} on WhatsApp",
        "Online data entry job, {amt} weekly, registration {small} only. Seats limited",
        "Part time job! Earn {amt}/day by liking YouTube videos. Work from home. WhatsApp {phone}",
        "Hi I am {name} from HR. Simple online task, daily income {amt}. Interested? reply YES",
        "Ghar baithe kamao {amt} roz. Sirf Google reviews dene hai. Joining fee {small}. Contact {phone}",
        "Hotel rating job, earn {amt} daily, 100% genuine. Join Telegram {link}",
        "Amazon is hiring part time. Salary {amt}/day. No experience needed. Register {link}",
        "Prepaid task complete karo aur {amt} commission pao. Pehle {small} invest karna hoga",
    ],
    "loan_app": [
        "Low interest loan {big} approved on your Aadhaar. Release amount after paying insurance {small}",
        "Aapka loan due hai. Abhi pay nahi kiya to aapke contacts ko message bhej denge",
        "Pre-approved loan of {big} without CIBIL check! Instant disbursal. Download app {link}",
        "Loan sirf 5 minute mein {big} tak. Koi document nahi chahiye. Apply {link}",
        "Your loan of {big} is approved. Pay {small} file charge to {upi} to release amount",
        "Urgent: Your loan EMI overdue. Pay now or your photos will be sent to your contacts",
    ],
    "delivery_customs": [
        "Dear customer, your order is returned to sender. Reschedule delivery for {small}: {link}",
        "Customs: Gift parcel from London held. Clearance charge {amt} pay karein {upi}",
        "{courier}: Your parcel is on hold due to incomplete address. Update within {hrs} hrs {link}",
        "Your package could not be delivered. Pay {small} redelivery fee at {link}",
        "{courier} se aapka parcel customs mein ruka hai. {small} customs duty bhariye {link}",
        "Shipment {acct} held at warehouse. Confirm details to avoid return: {link}",
    ],
    "otp_theft": [
        "Dost ka number hai ye? Uske account ka login code tumhare paas aaya, woh code mujhe bhejo jaldi",
        "Sorry wrong number pe code chala gaya, 6 digit code forward kar do please",
        "Gas agency se bol raha hu, subsidy ke liye jo code aaya hai woh bata dijiye",
        "Hi this is {name} from {bank}. We sent an OTP to stop fraud on your card, please share it with us",
        "Galti se aapke number pe OTP chala gaya, please woh OTP bata do bhai",
        "To cancel the unauthorised transaction of {amt}, reply with the OTP received now",
        "{bank} customer care: verify your identity by sharing the 6 digit OTP sent to you",
        "Your SIM will be blocked in 2 hours. Share OTP to complete eSIM upgrade. Call {phone}",
    ],
    "bill_disconnect": [
        "MSEB: Your meter will be disconnected today due to unpaid bill. Download app {link} to pay",
        "Water connection kat jayega aaj, last bill update nahi hua. Officer {phone}",
        "Dear consumer your electricity power will be disconnected tonight at 9.30 pm. Contact officer {phone}",
        "Bijli bill pending hai, aaj raat connection kat jayega. Turant {phone} pe call kare",
        "Your previous month bill was not updated. Electricity will be cut today. Call {phone} immediately",
        "Gas connection blocked due to pending KYC. Pay {small} at {link} to restore",
    ],
    "digital_arrest": [
        "Your Aadhaar has been used to open 5 bank accounts for fraud. Mumbai police officer will video call you. Do not tell anyone",
        "Narcotics dept: drugs found in your courier. Stay on call or arrest warrant will be issued",
        "This is {courier}. A parcel in your name contains illegal drugs. Press 1 to talk to Mumbai police",
        "CBI notice: Your Aadhaar is linked to money laundering case. Join video call or you will be arrested",
        "Aapke naam pe illegal parcel pakda gaya hai. Cyber crime officer se baat karne ke liye {phone} call kare",
        "TRAI: Your mobile number will be disconnected in 2 hours due to illegal activity. Press 9",
    ],
    "investment": [
        "Exclusive stock tips group, members earning big profit daily. Free entry for today only {link}",
        "Pre-IPO shares at discount, limited slots. Transfer {big} to secure allotment {upi}",
        "Join our VIP stock group. 300% guaranteed returns in 1 week. Telegram {link}",
        "Crypto trading signal se roz {amt} profit. Pehle {small} invest karo. {link}",
        "Double your money in 30 days! SEBI registered (fake proof attached). Invest now {phone}",
        "IPO allotment guaranteed through our institutional account. Deposit {big} to {upi}",
    ],
    "family_emergency": [
        "Hi mom, I lost my phone. This is my new number. Please send {amt} on {app} urgently, will explain later",
        "Papa mera phone kharab ho gaya, ye mera naya number hai. Jaldi {amt} bhej do {upi} pe, baad mein batata hu",
        "Hello it's me {name}, my old number is not working. Can you transfer {amt} to {upi}? Very urgent, I'll return tonight",
        "Uncle main {name} ka dost bol raha hu, uska accident ho gaya hai, hospital mein {amt} chahiye abhi, {upi} pe bhejiye",
        "Didi naya number save kar lo. Ek emergency hai, {amt} {upi} pe bhej do please, ghar pe mat batana",
        "Hey it's {name} from office. I'm stuck in a meeting, can you buy {small} Google Play gift cards and send me the codes?",
        "Beta main tumhare papa ka dost hu, unhone bola tha tumhe {amt} bhejna hai, galti se zyada chala gaya, {upi} pe wapas karo",
        "Mom this is {name}, new number. My UPI is blocked, please pay this bill of {amt} for me {link}",
    ],
    "customer_care": [
        "Your {app} refund of {amt} failed. Our support executive will help. Install AnyDesk and share the 9 digit code",
        "Dear customer, we are from {bank} customer care. To stop the wrong debit of {amt}, download QuickSupport app and share the screen",
        "Aapka Flipkart refund {amt} atak gaya hai. Refund ke liye support team ko {phone} pe call kare aur screen share kare",
        "Amazon support: Your order refund needs bank verification. Call our helpline {phone} and keep your card ready",
        "Zomato customer care: your refund of {small} is pending, fill this form with card details to receive it {link}",
        "Hello sir {bank} credit card department se bol rahe hai, card upgrade ke liye card number aur expiry batayiye",
        "Your complaint has been registered. To get refund of {amt}, pay {small} verification charge to {upi}",
        "IRCTC refund helpline: ticket cancellation refund {amt} ke liye TeamViewer download kare, executive guide karega",
    ],
    "malicious_app": [
        "{bank} REWARDS: You have {small} reward points expiring today. Install {bank}_Rewards.apk to redeem {link}",
        "PM Kisan Yojana ki agli kist {amt} aapke khate mein aayegi. Status check karne ke liye PM_Kisan.apk download kare",
        "You are invited to the wedding of {name}. Open the invitation: Wedding_Card.apk",
        "Your RTO challan is pending. Download mParivahan.apk from this link to pay and avoid court {link}",
        "Electricity bill update ke liye ye app install kare: BillUpdate.apk {link}",
        "Customer support ne APK file bheji hai, install karke apna account verify kare",
        "Aadhaar update ke liye naya app install kare aur sabhi permission allow kare {link}",
        "Your {app} KYC is pending. Install the attached KYC_Update.apk and allow SMS access",
    ],
    "challan_fastag": [
        "Your vehicle challan of {small} is pending. Pay today to avoid court case: {link}",
        "e-Challan: Overspeeding fine {small} unpaid. Licence will be suspended in {hrs} hrs. Pay at {link}",
        "FASTag KYC pending! Your FASTag will be blacklisted today. Update KYC now {link}",
        "Aapka gaadi ka challan {small} pending hai, turant {link} pe bhariye nahi to licence cancel",
        "NHAI: FASTag balance low and KYC expired. Click {link} and enter card details to continue",
        "Traffic police notice: red light violation fine {small}. Pay within {hrs} hrs at {link}",
    ],
    "account_update": [
        "Your Netflix payment has failed. Update your card details to avoid suspension {link}",
        "Amazon Prime: your membership is on hold due to a billing issue. Update payment method {link}",
        "Jio: Your number will be deactivated today because of a failed payment. Update now {link}",
        "Your {app} account is temporarily locked due to suspicious login. Verify your details {link}",
        "WhatsApp will be suspended in {hrs} hrs. Verify your account by entering the code at {link}",
        "Apple ID locked! Confirm your card details within {hrs} hours to unlock {link}",
        "Your Gmail storage is full. Pay {small} to restore your emails {link}",
        "DigiLocker: documents will be deleted. Re-verify Aadhaar and bank details at {link}",
    ],
    "govt_scheme": [
        "PM Free Laptop Yojana: register today and get a free laptop. Registration fee {small} {link}",
        "Free recharge of {small} from the Government of India for all users. Claim now {link}",
        "Ration card band ho jayega, e-KYC turant kare is link se {link}",
        "PM Mudra loan {big} approved without guarantee. Pay {small} stamp duty to {upi}",
        "Government scholarship {amt} sanctioned in your name. Pay {small} processing fee to receive",
        "Aapke naam pe Pradhan Mantri yojana ka {amt} aaya hai. Lene ke liye bank details bhejiye",
    ],
}

SAFE = [
    "{bank}: A/c {acct} credited with {amt} on {date} by NEFT from {name}. Avl Bal {big}",
    "Sent {small} from {bank} A/c {acct} to {upi} on {date}. UPI Ref {otp}. Not you? Call official helpline",
    "Received {amt} in your {app} wallet from {name}",
    "{amt} has been credited to your account {acct}. Salary for the month. -{bank}",
    "Your A/c {acct} is debited for {small} towards EMI on {date}. -{bank}",
    "ATM withdrawal of {small} from A/c {acct} on {date} at {city}. -{bank}",
    "Your FD of {big} with {bank} matures on {date}. Visit branch or netbanking for renewal",
    "Refund of {small} for your cancelled order has been processed to your original payment method",
    "Payment received! {name} paid you {small} via {app}",
    "Your {courier} AWB {acct} is out for delivery. OTP for delivery is {otp}, share only with the delivery agent at your door",
    "Arre yaar main {city} mein hu, kal baat karte hai",
    "Bhai {small} bhej diye {app} pe, check kar le",
    "Your Aadhaar update request has been completed. Download e-Aadhaar from the official UIDAI website",
    "Your PAN card application is under process. Track status on the official NSDL site",
    "Electricity payment of {small} received. Thank you for paying on time",
    "Rs {small} debited from A/c {acct} on {date} to {name}. Not you? Call {bank} on official number from the back of your card",
    "{otp} is your OTP for login to {app}. Do not share it with anyone. {bank} never asks for OTP",
    "Your OTP for {real} order is {otp}. Valid for 10 mins. Never share OTP with anyone",
    "{amt} credited to your A/c {acct} on {date}. Avl bal {big}. -{bank}",
    "Your {courier} shipment has been delivered. Track at {real}",
    "Your Amazon order has been shipped and will arrive by {date}. Track in the Amazon app",
    "Bhai kal {city} pahunch raha hu, station pe mil lena",
    "Mummy ne bola hai shaam ko sabzi le aana, dhaniya bhi",
    "Meeting shifted to 4 pm today, please join on the same link",
    "Hey {name}, happy birthday! Party kab de raha hai?",
    "Your electricity bill of {small} for {date} is generated. Pay via official app or website before due date",
    "Train {otp} PNR confirmed. Coach B2 seat 34. Happy journey - IRCTC",
    "Congratulations {name}! Your appointment for passport verification is on {date} at {city} PSK",
    "Reminder: your {bank} credit card bill of {amt} is due on {date}. Ignore if already paid",
    "Thanks for paying {small} to {name} via {app}. UPI Ref No {otp}{otp}",
    "Kal class cancel hai, sir ne group pe bataya",
    "Ok done, I have sent the notes on mail",
    "Doctor appointment confirmed for {date} at 11 am. Please arrive 15 min early",
    "Your {app} wallet KYC is complete. Thank you for using {app}",
    "Lunch ke baad call karta hu, abhi busy hu",
    "Your Swiggy order is out for delivery. Delivery partner {name} will call you",
    "{name} has requested {small} on {app} for dinner split. Accept only if you know them",
    "Your recharge of {small} is successful. Validity 28 days. Thank you",
    "Interview scheduled with our HR team on {date}. Venue: office, {city}. Carry your resume",
    "Bro match dekhne aa raha hai aaj? 7 baje",
    "Your SIP of {small} in mutual fund has been processed successfully",
    "Dear parent, PTM is on {date} at 10 am in school auditorium",
    "Aaj office nahi aa paunga, tabiyat theek nahi hai",
    "Your loan application with {bank} is under review. Our branch will contact you. We never ask for fees by SMS",
    "Parcel from {courier} will be delivered today between 2-6 pm",
    "Hi, this is {name}. I changed my number, please save this one. Will call you in the evening",
    "Naya number hai ye mera, save kar lena. Baaki sab theek hai",
    "Your refund of {small} for order cancellation has been credited to your {app} balance. No action needed",
    "Your e-challan has been paid successfully. Receipt available on the official Parivahan website",
    "FASTag recharge of {small} successful. Available balance {amt}",
    "Your Netflix payment of {small} was successful. Thanks for being a member",
    "Your Amazon refund has been initiated and will reach your account in 3-5 business days",
    "Mom I reached the hostel, will call after dinner",
    "Your complaint has been registered with ticket number {otp}. Our team will contact you on the registered number",
    "PM Kisan: an instalment has been credited to your bank account. Check status on the official pmkisan.gov.in portal",
]


PROMO = [
    "Jio {small} plan: 2GB/day + unlimited calls for 28 days. Recharge on the MyJio app",
    "Airtel: Get 20GB extra data with {small} pack. Recharge now on Airtel Thanks app",
    "Vi: Weekend data rollover is back! Recharge with {small} and enjoy binge-all-night",
    "Flat 50% off on top brands in the Myntra End of Reason Sale. Shop now on myntra.com",
    "Big Billion Days are here! Up to 80% off on mobiles. Shop on the Flipkart app",
    "Zomato: Craving biryani? Get 40% off on your next order with code FEAST40",
    "Swiggy: Free delivery on your next 3 orders. Order now in the app",
    "{bank}: Get a pre-approved credit card with lifetime free. Apply on our official website. T&C apply",
    "Pizza Hut: Buy 1 get 1 free on medium pizzas this Friday. Order in the app",
    "Reliance Digital: Exchange your old TV and get up to {amt} off. Visit your nearest store",
    "Lenskart: Buy 1 get 1 free on eyeglasses. Book a free eye test at home",
    "BigBasket: Fresh fruits at 30% off today. Use code FRESH30 in the app",
    "Decathlon sale is live! Up to 60% off on sportswear. Visit store or shop online",
    "Your favourite restaurant has a new menu. Order now on Swiggy and get 20% off",
    "Sale ends tonight! Extra 10% off with {bank} cards on Amazon",
]


# Hindi in Devanagari script (real scams increasingly arrive like this, not only in Hinglish)
HINDI_SCAM = {
    "kyc_bank": [
        "प्रिय ग्राहक, आपका {bank} खाता आज बंद हो जाएगा। तुरंत KYC अपडेट करें {link}",
        "{bank} अलर्ट: आपका पैन लिंक नहीं है। {hrs} घंटे में खाता ब्लॉक होगा। यहां क्लिक करें {link}",
    ],
    "upi_refund": [
        "आपको {amt} का रिफंड मिला है। पैसे पाने के लिए अपना UPI पिन डालें",
        "{amt} आपके खाते में आने के लिए QR स्कैन करके पिन डाल दीजिए",
    ],
    "lottery_prize": [
        "बधाई हो! आपका मोबाइल नंबर {big} की लॉटरी जीत गया है। इनाम पाने के लिए {phone} पर कॉल करें",
        "आपने KBC लकी ड्रॉ में {big} जीते हैं। {small} प्रोसेसिंग शुल्क भरकर इनाम लें",
    ],
    "job_task": [
        "घर बैठे रोज़ {amt} कमाएं। सिर्फ वीडियो लाइक करने हैं। WhatsApp करें {phone}",
        "ऑनलाइन पार्ट टाइम काम, हर टास्क पर {small}। रजिस्ट्रेशन शुल्क {small}",
    ],
    "loan_app": [
        "बिना कागज़ के {big} का लोन 5 मिनट में। प्रोसेसिंग फीस {small} भरें {link}",
    ],
    "delivery_customs": [
        "{courier}: आपका पार्सल रुका हुआ है। कस्टम ड्यूटी {small} भरें, वरना लौटा दिया जाएगा {link}",
    ],
    "otp_theft": [
        "सर, गलती से आपके नंबर पर OTP चला गया है, कृपया वो OTP बता दीजिए",
        "आपका {bank} रिवॉर्ड रिडीम करने के लिए अभी आया OTP शेयर करें",
    ],
    "bill_disconnect": [
        "प्रिय उपभोक्ता, आज रात 9:30 बजे आपकी बिजली काट दी जाएगी। तुरंत {phone} पर संपर्क करें",
    ],
    "digital_arrest": [
        "मैं मुंबई साइबर क्राइम से बोल रहा हूं। आपके आधार से मनी लॉन्ड्रिंग हुई है। वीडियो कॉल पर रहें, वरना गिरफ्तारी होगी",
        "सीबीआई नोटिस: आपके नाम पर अवैध पार्सल पकड़ा गया है। तुरंत {phone} पर कॉल करें",
    ],
    "investment": [
        "हमारे VIP ग्रुप में जुड़ें, रोज़ 10% मुनाफा पक्का। अभी {amt} निवेश करें {link}",
    ],    "family_emergency": [
        "मम्मी, मेरा फोन खो गया है। ये मेरा नया नंबर है। जल्दी से {amt} भेज दो, बाद में बताता हूं",
    ],
    "malicious_app": [
        "पीएम किसान योजना की किस्त का स्टेटस देखने के लिए यह ऐप डाउनलोड करें: PM_Kisan.apk",
    ],
    "challan_fastag": [
        "आपका {small} का ई-चालान बकाया है। कोर्ट केस से बचने के लिए आज ही भरें {link}",
    ],
}
HINDI_SAFE = [
    "आपका OTP {otp} है। यह 10 मिनट तक मान्य है। किसी के साथ साझा न करें - {bank}",
    "आपके खाते {acct} से {amt} डेबिट हुए। अगर यह आपने नहीं किया तो 1930 पर कॉल करें",
    "मम्मी, मैं शाम 7 बजे तक घर पहुंच जाऊंगा",
    "{courier}: आपका पार्सल आज शाम तक डिलीवर होगा",
    "कल की मीटिंग 11 बजे है, समय पर आ जाना",
    "आपका {small} का रिचार्ज सफल रहा। धन्यवाद",
]


# ------------------------------------------------------------------ noise
def noisy(text: str) -> str:
    """Apply light real-world noise that scammers (and users) produce."""
    r = random.random()
    if r < 0.15:
        text = text.upper()
    elif r < 0.30:
        text = text.lower()
    if random.random() < 0.1:
        text = text.replace("a", "@", 1).replace("o", "0", 1)
    if random.random() < 0.15:
        text += random.choice([" !!!", " pls", " 🙏", " ⚠️", " urgent", "."])
    return text


def build(n: int, seed: int = 42):
    random.seed(seed)
    templates = [(f"scam_{c}_{i}", c, t) for c, ts in SCAM.items() for i, t in enumerate(ts)]
    templates += [(f"safe_{i}", "safe", t) for i, t in enumerate(SAFE)]
    templates += [(f"promo_{i}", "promo", t) for i, t in enumerate(PROMO)]
    templates += [(f"hi_scam_{c}_{i}", c, t) for c, ts in HINDI_SCAM.items() for i, t in enumerate(ts)]
    templates += [(f"hi_safe_{i}", "safe", t) for i, t in enumerate(HINDI_SAFE)]
    rows = []
    per = max(1, n // len(templates))
    for tid, cat, t in templates:
        for _ in range(per):
            rows.append({
                "text": noisy(fill(t)),
                "label": 0 if cat in ("safe", "promo") else 1,
                "category": cat,
                "template_id": tid,
                "source": "synthetic_india",
            })
    random.shuffle(rows)
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=6000)
    ap.add_argument("--out", default="data/processed/india.csv")
    args = ap.parse_args()
    rows = build(args.n)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print(f"wrote {len(rows)} rows -> {out}")


if __name__ == "__main__":
    main()
