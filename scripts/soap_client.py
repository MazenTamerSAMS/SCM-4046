#!/usr/bin/env python3
"""Tiny SOAP 1.1 client for the GetAvailability operation (standard library only).

    python3 scripts/soap_client.py 4046-R1
    python3 scripts/soap_client.py BAD-ID        # prints the SOAP Fault
"""
import sys
import urllib.error
import urllib.request

URL = "http://localhost:8080/soap"
TEMPLATE = """<?xml version="1.0" encoding="utf-8"?>
<soap:Envelope xmlns:soap="http://schemas.xmlsoap.org/soap/envelope/" xmlns:tns="urn:scm4046:availability">
  <soap:Body>
    <tns:GetAvailability><tns:resourceId>{resource}</tns:resourceId></tns:GetAvailability>
  </soap:Body>
</soap:Envelope>"""


def pretty(xml: str) -> str:
    from xml.dom import minidom
    try:
        return minidom.parseString(xml.encode()).toprettyxml(indent="  ").split("\n", 1)[1].strip()
    except Exception:
        return xml


def main() -> int:
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    from xml.sax.saxutils import escape
    url = sys.argv[2] if len(sys.argv) > 2 else URL
    req = urllib.request.Request(
        url, data=TEMPLATE.format(resource=escape(sys.argv[1])).encode(),
        headers={"Content-Type": "text/xml; charset=utf-8",
                 "SOAPAction": "urn:scm4046:availability/GetAvailability"})
    try:
        with urllib.request.urlopen(req) as resp:
            print(f"HTTP {resp.status}\n{pretty(resp.read().decode())}")
            return 0
    except urllib.error.HTTPError as err:
        print(f"HTTP {err.code}\n{pretty(err.read().decode())}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
