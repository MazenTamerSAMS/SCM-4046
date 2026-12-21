"""Task 3: SOAP 1.1 endpoint, WSDL, response and Fault."""
import xml.etree.ElementTree as ET

from conftest import R1, new_loan

NS = {"s": "http://schemas.xmlsoap.org/soap/envelope/", "t": "urn:scm4046:availability"}
HEADERS = {"Content-Type": "text/xml; charset=utf-8", "SOAPAction": "urn:scm4046:availability/GetAvailability"}


def request_xml(resource_id: str) -> str:
    return f"""<?xml version="1.0" encoding="utf-8"?>
<soap:Envelope xmlns:soap="http://schemas.xmlsoap.org/soap/envelope/" xmlns:tns="urn:scm4046:availability">
  <soap:Body><tns:GetAvailability><tns:resourceId>{resource_id}</tns:resourceId></tns:GetAvailability></soap:Body>
</soap:Envelope>"""


def test_wsdl_is_served_and_well_formed(api):
    r = api.get("/soap?wsdl")
    assert r.status_code == 200
    root = ET.fromstring(r.text)
    assert root.tag.endswith("definitions")
    assert 'location="http://testserver/soap"' in r.text
    assert "GetAvailability" in r.text


def test_valid_request_reflects_a_rest_transaction(api, member):
    before = api.post("/soap", content=request_xml(R1), headers=HEADERS)
    assert before.status_code == 200
    new_loan(api, member, copies=3)  # REST transaction
    after = api.post("/soap", content=request_xml(R1), headers=HEADERS)
    body = ET.fromstring(after.text).find("s:Body/t:GetAvailabilityResponse", NS)
    assert body.findtext("t:resourceId", namespaces=NS) == R1
    assert body.findtext("t:capacity", namespaces=NS) == "4066"
    assert body.findtext("t:reserved", namespaces=NS) == "3"
    assert body.findtext("t:remaining", namespaces=NS) == "4063"


def test_invalid_resource_id_returns_a_soap_fault(api):
    r = api.post("/soap", content=request_xml("NOPE-1"), headers=HEADERS)
    assert r.status_code == 500  # SOAP 1.1 binds faults to HTTP 500
    fault = ET.fromstring(r.text).find("s:Body/s:Fault", NS)
    assert fault.findtext("faultcode") == "soap:Client"
    assert "NOPE-1" in fault.findtext("faultstring")


def test_malformed_and_unsupported_requests_return_faults(api):
    for content in ("<not-xml", "<a/>", request_xml("").replace("GetAvailability", "Other")):
        r = api.post("/soap", content=content, headers=HEADERS)
        assert r.status_code == 500 and "<soap:Fault>" in r.text
    assert "resourceId is required" in api.post("/soap", content=request_xml(""), headers=HEADERS).text


def test_xml_entity_attacks_are_refused(api):
    evil = """<?xml version="1.0"?><!DOCTYPE x [<!ENTITY e SYSTEM "file:///etc/passwd">]>
<soap:Envelope xmlns:soap="http://schemas.xmlsoap.org/soap/envelope/"><soap:Body>&e;</soap:Body></soap:Envelope>"""
    r = api.post("/soap", content=evil, headers=HEADERS)
    assert r.status_code == 500 and "root:" not in r.text


def test_server_fault_when_availability_service_is_down(broken_api):
    r = broken_api.post("/soap", content=request_xml(R1), headers=HEADERS)
    assert r.status_code == 500 and "soap:Server" in r.text
