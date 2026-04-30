from flask import Flask, request, jsonify
from flask_cors import CORS
import requests

app = Flask(__name__)
CORS(app)  # Allow requests from your GitHub Pages website

BASE_URL = "https://backend.cdsc.com.np/api/meroShare"

def get_headers(token=None):
    headers = {
        "Content-Type": "application/json",
        "User-Agent": "Mozilla/5.0"
    }
    if token:
        headers["Authorization"] = token
    return headers


def login(dp_id, username, password):
    """Login to MeroShare and return auth token"""
    url = f"{BASE_URL}/auth/"
    payload = {
        "clientId": dp_id,
        "username": username,
        "password": password
    }
    response = requests.post(url, json=payload, headers=get_headers())
    if response.status_code == 200:
        return response.json().get("token")
    else:
        raise Exception(f"Login failed: {response.text}")


def get_applicable_issues(token):
    """Get list of currently open IPOs"""
    url = f"{BASE_URL}/companyShare/applicableIssue/"
    response = requests.get(url, headers=get_headers(token))
    if response.status_code == 200:
        return response.json()
    else:
        raise Exception(f"Could not fetch IPO list: {response.text}")


def get_current_ordinary_ipo(token):
    """Find the current ordinary share IPO"""
    issues = get_applicable_issues(token)
    for issue in issues:
        share_type = issue.get("shareTypeName", "").lower()
        if "ordinary" in share_type or "ipo" in share_type.lower():
            return issue
    raise Exception("No current ordinary share IPO found at this time.")


def get_bank_details(token):
    """Get user's bank/ASBA details"""
    url = f"{BASE_URL}/bank/"
    response = requests.get(url, headers=get_headers(token))
    if response.status_code == 200:
        banks = response.json()
        if banks:
            return banks[0]  # Use first bank
    raise Exception("Could not fetch bank details.")


def get_account_details(token, bank_code):
    """Get bank account number for application"""
    url = f"{BASE_URL}/bank/{bank_code}"
    response = requests.get(url, headers=get_headers(token))
    if response.status_code == 200:
        return response.json()
    raise Exception("Could not fetch account details.")


def apply_ipo(token, company_share_id, crn, kitta, account_number, bank_code, account_type_code, branch_code, customer_code):
    """Submit IPO application"""
    url = f"{BASE_URL}/applicantForm/"
    payload = {
        "accountBranchId": branch_code,
        "accountNumber": account_number,
        "accountTypeId": account_type_code,
        "appliedKitta": str(kitta),
        "bankId": bank_code,
        "boid": customer_code,
        "companyShareId": company_share_id,
        "crnNumber": crn,
        "customerId": customer_code,
        "demat": customer_code,
        "transactionPIN": ""  # Will be added if needed
    }
    response = requests.post(url, json=payload, headers=get_headers(token))
    if response.status_code == 200 or response.status_code == 201:
        return response.json()
    else:
        raise Exception(f"Application failed: {response.text}")


@app.route("/", methods=["GET"])
def home():
    return jsonify({"status": "MeroShare IPO Backend is running!"})


@app.route("/get-dp-list", methods=["GET"])
def get_dp_list():
    """Return list of DPs/banks for the login dropdown"""
    try:
        url = f"{BASE_URL}/capital/"
        response = requests.get(url, headers=get_headers())
        if response.status_code == 200:
            return jsonify({"success": True, "data": response.json()})
        else:
            return jsonify({"success": False, "message": "Could not fetch DP list"})
    except Exception as e:
        return jsonify({"success": False, "message": str(e)})


@app.route("/apply-ipo", methods=["POST"])
def apply_ipo_route():
    """
    Main endpoint: receives credentials + kitta, logs in, and applies for IPO
    Expected JSON body:
    {
        "dp_id": "...",
        "username": "...",
        "password": "...",
        "crn": "...",
        "kitta": 10,
        "transaction_pin": "..."
    }
    """
    try:
        data = request.get_json()

        dp_id = data.get("dp_id")
        username = data.get("username")
        password = data.get("password")
        crn = data.get("crn")
        kitta = int(data.get("kitta", 10))
        transaction_pin = data.get("transaction_pin", "")

        if not all([dp_id, username, password, crn]):
            return jsonify({"success": False, "message": "Missing required fields."}), 400

        # Step 1: Login
        token = login(dp_id, username, password)

        # Step 2: Find current IPO
        ipo = get_current_ordinary_ipo(token)
        company_share_id = ipo.get("companyShareId")
        company_name = ipo.get("companyName", "Unknown Company")

        # Step 3: Get bank details
        bank = get_bank_details(token)
        bank_code = bank.get("id")
        bank_name = bank.get("name")

        # Step 4: Get account details
        account_info = get_account_details(token, bank_code)
        account_number = account_info.get("accountNumber")
        account_type_code = account_info.get("accountType", {}).get("id")
        branch_code = account_info.get("branch", {}).get("id")
        customer_code = account_info.get("boid")

        # Step 5: Apply
        result = apply_ipo(
            token=token,
            company_share_id=company_share_id,
            crn=crn,
            kitta=kitta,
            account_number=account_number,
            bank_code=bank_code,
            account_type_code=account_type_code,
            branch_code=branch_code,
            customer_code=customer_code
        )

        return jsonify({
            "success": True,
            "message": f"Successfully applied for {company_name} - {kitta} kitta!",
            "bank": bank_name,
            "account": account_number,
            "details": result
        })

    except Exception as e:
        return jsonify({"success": False, "message": str(e)}), 500


@app.route("/check-ipo", methods=["POST"])
def check_ipo():
    """
    Check if any IPO is currently open (without applying)
    """
    try:
        data = request.get_json()
        dp_id = data.get("dp_id")
        username = data.get("username")
        password = data.get("password")

        token = login(dp_id, username, password)
        ipo = get_current_ordinary_ipo(token)

        return jsonify({
            "success": True,
            "company": ipo.get("companyName"),
            "share_type": ipo.get("shareTypeName"),
            "close_date": ipo.get("closeDate"),
            "min_unit": ipo.get("minUnit"),
            "max_unit": ipo.get("maxUnit"),
            "company_share_id": ipo.get("companyShareId")
        })

    except Exception as e:
        return jsonify({"success": False, "message": str(e)}), 500


if __name__ == "__main__":
    app.run(debug=False, host="0.0.0.0", port=10000)
