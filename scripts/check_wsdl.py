#!/usr/bin/env python3
"""Independent check: load the live WSDL with the zeep SOAP library and call the operation.

    pip install zeep
    python3 scripts/check_wsdl.py [http://localhost:8080/soap?wsdl]
"""
import sys

from zeep import Client
from zeep.exceptions import Fault

url = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8080/soap?wsdl"
client = Client(url)
print("operations:", [op for svc in client.wsdl.services.values()
                      for port in svc.ports.values() for op in port.binding._operations])
print("typed response:", client.service.GetAvailability(resourceId="4046-R2"))
try:
    client.service.GetAvailability(resourceId="BAD-ID")
except Fault as fault:
    print("typed fault   :", fault.code, "-", fault.message)
