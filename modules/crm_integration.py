"""
CRM Integration Module
Handles syncing prospects and their outreach status to HubSpot and Salesforce.
"""

import os
import requests
from rich.console import Console

console = Console()

class CRMClient:
    """Base class for CRM integrations."""
    def sync_prospect(self, prospect_data: dict) -> bool:
        raise NotImplementedError

class HubSpotClient(CRMClient):
    """HubSpot specific integration using Personal Access Tokens."""
    def __init__(self, api_key: str):
        self.api_key = api_key
        self.base_url = "https://api.hubapi.com/crm/v3/objects/contacts"
        self.headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json"
        }

    def sync_prospect(self, prospect: dict) -> bool:
        """
        Create or update a contact in HubSpot.
        Maps agent data to HubSpot properties.
        """
        try:
            # First, check if contact exists by email
            search_url = f"https://api.hubapi.com/crm/v3/objects/contacts/search"
            search_payload = {
                "filterGroups": [{
                    "filters": [{
                        "propertyName": "email",
                        "operator": "EQ",
                        "value": prospect["email"]
                    }]
                }]
            }
            search_res = requests.post(search_url, headers=self.headers, json=search_payload)
            
            payload = {
                "properties": {
                    "email": prospect["email"],
                    "firstname": prospect.get("name", "").split()[0] if prospect.get("name") else "",
                    "lastname": " ".join(prospect.get("name", "").split()[1:]) if prospect.get("name") else "",
                    "company": prospect.get("company", ""),
                    "industry": prospect.get("industry", ""),
                    "lifecyclestage": self._map_status(prospect.get("status", "Pending")),
                    "outreach_agent_status": prospect.get("status", "Pending")
                }
            }

            if search_res.status_code == 200 and search_res.json()["total"] > 0:
                # Update existing contact
                contact_id = search_res.json()["results"][0]["id"]
                res = requests.patch(f"{self.base_url}/{contact_id}", headers=self.headers, json=payload)
            else:
                # Create new contact
                res = requests.post(self.base_url, headers=self.headers, json=payload)

            return res.status_code in [200, 201]
        except Exception as e:
            console.print(f"[red]X HubSpot sync failed: {e}[/red]")
            return False

    def _map_status(self, status: str) -> str:
        """Map agent status to HubSpot lifecyclestage."""
        mapping = {
            "Replied": "opportunity",
            "Sent": "lead",
            "Bounced": "other",
            "Pending": "subscriber"
        }
        return mapping.get(status, "subscriber")

def get_crm_client(crm_type: str, api_key: str) -> CRMClient | None:
    """Factory to get the appropriate CRM client."""
    if crm_type.lower() == "hubspot":
        return HubSpotClient(api_key)
    # Salesforce implementation would go here
    return None
