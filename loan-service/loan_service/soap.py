"""SOAP 1.1 endpoint (document/literal) exposing a read-only availability lookup.

The lookup itself is answered by Service B over gRPC. The envelope is parsed with
defusedxml so DTDs and entity expansion are rejected.
"""
from xml.sax.saxutils import escape

from defusedxml import ElementTree
from defusedxml.common import DefusedXmlException
from xml.etree.ElementTree import ParseError

from loan_service.availability_client import (
    AvailabilityClient, AvailabilityRejected, AvailabilityUnavailable)

TNS = "urn:scm4046:availability"
SOAP_ENV = "http://schemas.xmlsoap.org/soap/envelope/"
SOAP_ACTION = f"{TNS}/GetAvailability"
MAX_BODY = 64 * 1024


def wsdl(location: str) -> str:
    return f"""<?xml version="1.0" encoding="utf-8"?>
<wsdl:definitions name="AvailabilityService"
    targetNamespace="{TNS}"
    xmlns:tns="{TNS}"
    xmlns:wsdl="http://schemas.xmlsoap.org/wsdl/"
    xmlns:soap="http://schemas.xmlsoap.org/wsdl/soap/"
    xmlns:xsd="http://www.w3.org/2001/XMLSchema">
  <wsdl:types>
    <xsd:schema targetNamespace="{TNS}" elementFormDefault="qualified">
      <xsd:element name="GetAvailability">
        <xsd:complexType>
          <xsd:sequence>
            <xsd:element name="resourceId" type="xsd:string"/>
          </xsd:sequence>
        </xsd:complexType>
      </xsd:element>
      <xsd:element name="GetAvailabilityResponse">
        <xsd:complexType>
          <xsd:sequence>
            <xsd:element name="resourceId" type="xsd:string"/>
            <xsd:element name="capacity" type="xsd:int"/>
            <xsd:element name="reserved" type="xsd:int"/>
            <xsd:element name="remaining" type="xsd:int"/>
          </xsd:sequence>
        </xsd:complexType>
      </xsd:element>
    </xsd:schema>
  </wsdl:types>
  <wsdl:message name="GetAvailabilityIn">
    <wsdl:part name="parameters" element="tns:GetAvailability"/>
  </wsdl:message>
  <wsdl:message name="GetAvailabilityOut">
    <wsdl:part name="parameters" element="tns:GetAvailabilityResponse"/>
  </wsdl:message>
  <wsdl:portType name="AvailabilityPortType">
    <wsdl:operation name="GetAvailability">
      <wsdl:input message="tns:GetAvailabilityIn"/>
      <wsdl:output message="tns:GetAvailabilityOut"/>
    </wsdl:operation>
  </wsdl:portType>
  <wsdl:binding name="AvailabilityBinding" type="tns:AvailabilityPortType">
    <soap:binding style="document" transport="http://schemas.xmlsoap.org/soap/http"/>
    <wsdl:operation name="GetAvailability">
      <soap:operation soapAction="{SOAP_ACTION}"/>
      <wsdl:input><soap:body use="literal"/></wsdl:input>
      <wsdl:output><soap:body use="literal"/></wsdl:output>
    </wsdl:operation>
  </wsdl:binding>
  <wsdl:service name="AvailabilityService">
    <wsdl:port name="AvailabilityPort" binding="tns:AvailabilityBinding">
      <soap:address location="{escape(location)}"/>
    </wsdl:port>
  </wsdl:service>
</wsdl:definitions>
"""


def _envelope(inner: str) -> str:
    return (f'<?xml version="1.0" encoding="utf-8"?>'
            f'<soap:Envelope xmlns:soap="{SOAP_ENV}"><soap:Body>{inner}</soap:Body></soap:Envelope>')


def fault(code: str, message: str) -> str:
    return _envelope(f"<soap:Fault><faultcode>soap:{code}</faultcode>"
                     f"<faultstring>{escape(message)}</faultstring></soap:Fault>")


def _response(a) -> str:
    return _envelope(
        f'<tns:GetAvailabilityResponse xmlns:tns="{TNS}">'
        f"<tns:resourceId>{escape(a.resource_id)}</tns:resourceId>"
        f"<tns:capacity>{a.capacity}</tns:capacity>"
        f"<tns:reserved>{a.reserved}</tns:reserved>"
        f"<tns:remaining>{a.remaining}</tns:remaining>"
        f"</tns:GetAvailabilityResponse>")


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


async def handle(body: bytes, client: AvailabilityClient) -> tuple[int, str]:
    """Process one SOAP request. Returns (http_status, xml). Faults use HTTP 500 per SOAP 1.1."""
    if len(body) > MAX_BODY:
        return 500, fault("Client", "Request too large")
    try:
        root = ElementTree.fromstring(body, forbid_dtd=True)
    except (ParseError, DefusedXmlException):
        return 500, fault("Client", "Malformed XML request")
    if root.tag != f"{{{SOAP_ENV}}}Envelope":
        return 500, fault("VersionMismatch", "Expected a SOAP 1.1 envelope")
    soap_body = root.find(f"{{{SOAP_ENV}}}Body")
    operation = next(iter(soap_body), None) if soap_body is not None else None
    if operation is None or operation.tag != f"{{{TNS}}}GetAvailability":
        return 500, fault("Client", "Unsupported operation; expected GetAvailability")
    node = operation.find(f"{{{TNS}}}resourceId")
    resource_id = (node.text or "").strip() if node is not None else ""
    if not resource_id:
        return 500, fault("Client", "resourceId is required")
    try:
        availability = await client.get_availability(resource_id)
    except AvailabilityRejected as exc:
        return 500, fault("Client", exc.message or "Invalid resource")
    except AvailabilityUnavailable:
        return 500, fault("Server", "Availability service is not reachable")
    return 200, _response(availability)
