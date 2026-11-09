import os

os.environ["LLM_PROVIDER"] = "fake"
os.environ["CRM_PROVIDER"] = "sqlite"
os.environ["TRUSTCAMPAIGN_TENANT"] = "demo"
os.environ["JWT_SECRET"] = "test-jwt-secret-not-for-production-use"
os.environ["TRUSTCAMPAIGN_TEST"] = "1"

from trustcampaign.infra.wiring import configure

configure()
