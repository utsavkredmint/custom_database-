from pymongo import MongoClient
from pymongo.errors import ConnectionFailure
import os  # Import the os module to access environment variables

# 1.  Get the MongoDB URI from an environment variable (recommended for security)
MONGO_URI = os.environ.get("MONGO_URI")

# 2.  Error handling for missing URI (important!)
if not MONGO_URI:
    print("Error: MONGO_URI environment variable not set.  Cannot connect to MongoDB.")
    exit(1)  # Exit the script if the URI is not available

# 3.  Connect to MongoDB
try:
    client = MongoClient(MONGO_URI)
    #  This will throw a ConnectionFailure exception if the connection fails
    client.admin.command('ping') # try a ping to see if you can connect
    print("Successfully connected to MongoDB!")  # Optional:  Confirmation message
except ConnectionFailure as e:
    print(f"Could not connect to MongoDB: {e}")
    exit(1)  # Exit the script on connection failure

# 4. Access the database and collection
try:
    db = client.get_default_database()  # Gets the database defined in the URI
    collection = db["anchor_sub_collection"]  # Replace with your actual collection name

    # 5.  The MongoDB query (translated from the JavaScript)
    query = {"_id": "ASC-525"}  #  The search filter
    projection = {  #  Include all fields (or you can project only specific fields)
        "_id": 1,
        "userId": 1,
        "name": 1,
        "invoiceId": 1,
        "principalAmount": 1,
        "paidPrincipalAmount": 1,
        "pendingPrincipalAmount": 1,
        "interestRate": 1,
        "interestAmount": 1,
        "paidInterestAmount": 1,
        "interestDays": 1,
        "penaltyAmount": 1,
        "paidPenaltyAmount": 1,
        "waivedPenaltyAmount": 1,
        "waivedPenalty": 1,
        "waivedBounceAmount": 1,
        "bounceAmount": 1,
        "paidBounceAmount": 1,
        "amount": 1,
        "paidAmount": 1,
        "receivedAmount": 1,
        "overdueIntAmt": 1,
        "paidOverdueIntAmt": 1,
        "overdueAmt": 1,
        "overdueIntDays": 1,
        "emiNo": 1,
        "cmStatus": 1,
        "status": 1,
        "isSettle": 1,
        "type": 1,
        "date": 1,
        "interestStartDate": 1,
        "lastPaymentDate": 1,
        "initialDate": 1,
        "initialAmount": 1,
        "initialInterestAmount": 1,
        "initialPrincipalAmount": 1,
        "frequency": 1,
        "refId": 1,
        "refType": 1,
        "retryCnt": 1,
        "cvn": 1,
        "durationType": 1,
        "disbursalDate": 1,
        "retailerId": 1,
        "loanId": 1,
        "seqId": 1,
        "statusPriority": 1,
        "pendingInterestAmount": 1,
        "invoiceDate": 1,
        "totalIntAmt": 1,
        "intEndDate": 1,
        "isBooked": 1,
        "partnerId": 1,
        "lenderId": 1,
        "lastModifiedByName": 1,
        "creationDate": 1,
        "lastModifiedDate": 1,
        "lastModifiedBy": 1,
        "_class": 1,
    }

    # 6. Execute the query and get the result
    result = collection.find_one(query, projection)

    # 7. Process and use the result (within your bot logic)
    if result:
        print("Document found:")
        for key, value in result.items():
            print(f"  {key}: {value}")

        #  Here you would use the 'result' dictionary in your bot.
        #  For example, to send the 'name' to the user:
        #  bot.send_message(chat_id, f"The name is: {result['name']}")
    else:
        print("Document not found.")
except Exception as e:
    print(f"An error occurred during the query: {e}")
finally:
    # 8. Close the connection (important!)
    client.close()
    print("MongoDB connection closed.")