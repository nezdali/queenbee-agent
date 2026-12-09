def _normalize_whois_query(value: str) -> dict:
    import ipaddress
    import re
    from urllib.parse import urlsplit

    raw = str(value or "").strip()
    if not raw:
        return {"error": "Please provide a hostname, domain, IPv4, or IPv6 address."}

    candidate = raw
    if "://" in candidate:
        parsed = urlsplit(candidate)
        candidate = parsed.hostname or ""
    else:
        candidate = candidate.split("?", 1)[0].split("#", 1)[0]
        if "/" in candidate:
            try:
                network = ipaddress.ip_network(candidate, strict=False)
                return {"kind": "network", "query": str(network), "display": str(network)}
            except ValueError:
                candidate = candidate.split("/", 1)[0]
        if "@" in candidate:
            candidate = candidate.rsplit("@", 1)[-1]
        candidate = candidate.strip("[]")
        if candidate.count(":") == 1 and candidate.rsplit(":", 1)[1].isdigit():
            candidate = candidate.rsplit(":", 1)[0]

    candidate = candidate.strip().rstrip(".")
    try:
        address = ipaddress.ip_address(candidate)
        return {"kind": "ip", "query": str(address), "display": str(address)}
    except ValueError:
        pass

    try:
        network = ipaddress.ip_network(candidate, strict=False)
        return {"kind": "network", "query": str(network), "display": str(network)}
    except ValueError:
        pass

    try:
        ascii_name = candidate.encode("idna").decode("ascii").lower()
    except UnicodeError:
        return {"error": "Please provide a valid hostname or domain name."}

    if len(ascii_name) > 253 or "." not in ascii_name:
        return {"error": "Please provide a fully qualified hostname or domain, such as example.com."}
    labels = ascii_name.split(".")
    if any(
        not label
        or len(label) > 63
        or not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]*[a-z0-9])?", label)
        for label in labels
    ):
        return {"error": "Please provide a valid hostname or domain name."}
    return {"kind": "domain", "query": ascii_name, "display": candidate.lower()}


def _domain_candidates(hostname: str) -> list[str]:
    labels = hostname.split(".")
    return [".".join(labels[index:]) for index in range(max(1, len(labels) - 1))]


async def run(context: dict) -> str:
    try:
        from tool_utils import fetch_json, parse_args
        from datetime import datetime
        from urllib.parse import quote

        args = context.get("args")
        if not args:
            args = parse_args(context)
        if not args:
            return "Please provide a hostname, domain, or IP address, e.g. whois example.com."

        raw_input = args[0].strip()
        if not raw_input:
            return "Please provide a hostname, domain, or IP address, e.g. whois example.com."

        normalized = _normalize_whois_query(raw_input)
        if normalized.get("error"):
            return normalized["error"]

        lookup_query = normalized["query"]
        display_value = normalized["display"]
        query_kind = normalized["kind"]
        is_network = query_kind == "network"
        detected_version = None
        if query_kind in {"ip", "network"}:
            import ipaddress
            detected_version = ipaddress.ip_network(lookup_query, strict=False).version

        if query_kind == "domain":
            candidates = _domain_candidates(lookup_query)
            data = None
            status = 404
            lookup_url = ""
            for candidate in candidates:
                lookup_url = f"https://rdap.org/domain/{quote(candidate, safe='')}"
                data, status = await fetch_json(lookup_url, timeout=20)
                if status != 404:
                    lookup_query = candidate
                    break
        else:
            encoded_query = quote(lookup_query, safe=":/")
            lookup_url = f"https://rdap.org/ip/{encoded_query}"
            data, status = await fetch_json(lookup_url, timeout=20)

        if not data:
            if status == 404:
                return f"No RDAP registration record was found for {display_value}."
            if status:
                return f"RDAP lookup failed with status code {status}. Please try again later."
            return "RDAP lookup failed due to a network error."

        if status and status >= 400:
            message = None
            if isinstance(data, dict):
                message = data.get("title") or data.get("detail") or data.get("description")
            return f"RDAP lookup failed: {message or 'unknown error'} (status {status})."

        if not isinstance(data, dict):
            return "Unexpected response format from RDAP."

        def format_datetime(value):
            if not value:
                return "Not provided"
            try:
                normalized = str(value).replace("Z", "+00:00")
                dt = datetime.fromisoformat(normalized)
                return dt.strftime("%Y-%m-%d %H:%M UTC")
            except Exception:
                return str(value)

        def normalize_vcard_value(val):
            if val is None:
                return None
            if isinstance(val, dict):
                for key in ("text", "uri", "value"):
                    if val.get(key):
                        return val.get(key)
                return None
            if isinstance(val, list):
                flat = [str(item) for item in val if item]
                return ", ".join(flat)
            return str(val)

        root_entities = data.get("entities")
        if not isinstance(root_entities, list):
            root_entities = []

        def walk_entities(items):
            for entity in items:
                if not isinstance(entity, dict):
                    continue
                yield entity
                children = entity.get("entities")
                if isinstance(children, list):
                    yield from walk_entities(children)

        entities = list(walk_entities(root_entities))

        def extract_entities(role_names):
            if isinstance(role_names, str):
                role_set = {role_names.lower()}
            else:
                role_set = {str(name).lower() for name in role_names if name}
            matches = []
            for entity in entities:
                roles = {str(r).lower() for r in entity.get("roles", []) if isinstance(r, str)}
                if not roles.intersection(role_set):
                    continue
                info = {}
                handle = entity.get("handle")
                if handle:
                    info["handle"] = handle
                if roles:
                    info["roles"] = sorted(roles)
                vcard = entity.get("vcardArray")
                if vcard and isinstance(vcard, list) and len(vcard) >= 2:
                    for item in vcard[1]:
                        if not isinstance(item, list) or len(item) < 4:
                            continue
                        key = item[0]
                        value = normalize_vcard_value(item[3])
                        if not value:
                            continue
                        if key == "fn":
                            info["name"] = value
                        elif key == "org":
                            info["org"] = value
                        elif key == "email":
                            info.setdefault("emails", []).append(value.replace("mailto:", ""))
                        elif key == "tel":
                            info.setdefault("phones", []).append(value.replace("tel:", ""))
                        elif key == "adr":
                            info["address"] = value.replace(" ,", ",")
                remarks = entity.get("remarks")
                if isinstance(remarks, list):
                    remark_texts = []
                    for remark in remarks:
                        desc = remark.get("description")
                        if isinstance(desc, list):
                            remark_texts.extend([str(entry) for entry in desc if entry])
                        elif isinstance(desc, str):
                            remark_texts.append(desc)
                    if remark_texts:
                        info["remarks"] = " | ".join(remark_texts)
                matches.append(info)
            return matches

        def format_contact(info):
            if not info:
                return None
            parts = []
            name = info.get("name")
            org = info.get("org")
            if name and org and name.lower() != org.lower():
                parts.append(f"{name} ({org})")
            elif name:
                parts.append(name)
            elif org:
                parts.append(org)
            handle = info.get("handle")
            if handle:
                parts.append(f"Handle: {handle}")
            emails = info.get("emails")
            if emails:
                parts.append("Emails: " + ", ".join(emails))
            phones = info.get("phones")
            if phones:
                parts.append("Phones: " + ", ".join(phones))
            address = info.get("address")
            if address:
                parts.append("Address: " + address)
            roles = info.get("roles")
            if roles:
                parts.append("Roles: " + ", ".join(roles))
            remarks = info.get("remarks")
            if remarks:
                parts.append("Remarks: " + remarks)
            return " | ".join(parts) if parts else None

        def format_contact_group(label, contact_infos):
            formatted = []
            for info in contact_infos or []:
                entry = format_contact(info)
                if entry:
                    formatted.append(f"- {entry}")
            if not formatted:
                return None
            return label + ":\n" + "\n".join(formatted)

        events = data.get("events") or []

        def find_event(action_names):
            if isinstance(action_names, (list, tuple, set)):
                targets = [str(name).lower() for name in action_names]
            else:
                targets = [str(action_names).lower()]
            for target in targets:
                for event in events:
                    event_action = str(event.get("eventAction", "")).lower()
                    if event_action == target:
                        return event.get("eventDate")
            return None

        status_entries = []
        for status_entry in data.get("status") or []:
            if isinstance(status_entry, str):
                status_entries.append(status_entry)
            elif isinstance(status_entry, dict):
                value = status_entry.get("status")
                if value:
                    status_entries.append(str(value))
            else:
                status_entries.append(str(status_entry))

        cidr_blocks = []
        for cidr in data.get("cidr0_cidrs") or []:
            prefix = cidr.get("v4prefix") or cidr.get("v6prefix")
            length = cidr.get("length")
            if prefix and length is not None:
                cidr_blocks.append(f"{prefix}/{length}")

        start_addr = data.get("startAddress")
        end_addr = data.get("endAddress")
        range_size = None
        if start_addr and end_addr:
            try:
                start_ip = ipaddress.ip_address(start_addr)
                end_ip = ipaddress.ip_address(end_addr)
                if start_ip.version == end_ip.version:
                    size_value = int(end_ip) - int(start_ip) + 1
                    if size_value > 0:
                        range_size = f"{size_value:,} addresses"
            except Exception:
                range_size = None

        lines = []
        lines.append(f"Query: {display_value}")
        if query_kind == "domain":
            lines.append("Interpretation: domain/hostname")
            if lookup_query != normalized["query"]:
                lines.append(f"Registration domain: {lookup_query}")
        elif is_network:
            lines.append("Interpretation: IP network")
        elif detected_version is not None:
            lines.append(f"Interpretation: IPv{detected_version} address")
        handle = data.get("handle")
        if handle:
            lines.append(f"Handle: {handle}")
        name = data.get("name")
        if name:
            lines.append(f"Name: {name}")
        domain_name = data.get("ldhName")
        if domain_name:
            lines.append(f"Domain: {domain_name}")
        unicode_name = data.get("unicodeName")
        if unicode_name and unicode_name != domain_name:
            lines.append(f"Unicode domain: {unicode_name}")
        object_class = data.get("objectClassName")
        if object_class:
            lines.append(f"Object class: {object_class}")
        ip_version_field = data.get("ipVersion")
        if ip_version_field:
            lines.append(f"IP version: {ip_version_field}")
        elif detected_version is not None:
            lines.append(f"IP version: IPv{detected_version}")
        network_type = data.get("type")
        if network_type:
            lines.append(f"Type: {network_type}")
        if start_addr and end_addr:
            lines.append(f"Address range: {start_addr} – {end_addr}")
            if range_size:
                lines.append(f"Range size: {range_size}")
        elif start_addr:
            lines.append(f"Start address: {start_addr}")
        elif end_addr:
            lines.append(f"End address: {end_addr}")
        country = data.get("country")
        if country:
            lines.append(f"Country: {country}")
        parent_handle = data.get("parentHandle")
        if parent_handle:
            lines.append(f"Parent handle: {parent_handle}")
        port43 = data.get("port43")
        if port43:
            lines.append(f"Port43: {port43}")
        if status_entries:
            lines.append("Status: " + ", ".join(status_entries))
        if cidr_blocks:
            lines.append("CIDR: " + ", ".join(cidr_blocks))

        registration_date = find_event(["registration"])
        last_changed = find_event(["last changed", "last update"])
        rdap_update = find_event(["last update of rdap database"])
        if registration_date:
            lines.append(f"Registered: {format_datetime(registration_date)}")
        if last_changed:
            lines.append(f"Last changed: {format_datetime(last_changed)}")
        if rdap_update:
            lines.append(f"RDAP last update: {format_datetime(rdap_update)}")
        expiration_date = find_event(["expiration"])
        if expiration_date:
            lines.append(f"Expires: {format_datetime(expiration_date)}")

        nameservers = []
        for nameserver in data.get("nameservers") or []:
            if isinstance(nameserver, dict):
                ns_name = nameserver.get("unicodeName") or nameserver.get("ldhName")
                if ns_name:
                    nameservers.append(str(ns_name))
        if nameservers:
            lines.append("Nameservers: " + ", ".join(nameservers))

        secure_dns = data.get("secureDNS") or {}
        if isinstance(secure_dns, dict) and "delegationSigned" in secure_dns:
            lines.append("DNSSEC: " + ("signed" if secure_dns["delegationSigned"] else "unsigned"))

        registrar_group = format_contact_group("Registrar", extract_entities(["registrar"]))
        if registrar_group:
            lines.append(registrar_group)
        abuse_group = format_contact_group("Abuse Contacts", extract_entities(["abuse"]))
        if abuse_group:
            lines.append(abuse_group)
        admin_group = format_contact_group("Administrative Contacts", extract_entities(["administrative", "admin"]))
        if admin_group:
            lines.append(admin_group)
        tech_group = format_contact_group("Technical Contacts", extract_entities(["technical", "tech"]))
        if tech_group:
            lines.append(tech_group)
        registrant_group = format_contact_group("Registrant Contacts", extract_entities(["registrant"]))
        if registrant_group:
            lines.append(registrant_group)
        elif query_kind == "domain":
            lines.append("Registrant: Not published by the registry (privacy/redaction).")
        noc_group = format_contact_group("NOC Contacts", extract_entities(["noc"]))
        if noc_group:
            lines.append(noc_group)

        def collect_texts(blocks):
            texts = []
            for block in blocks or []:
                description = block.get("description")
                if isinstance(description, list):
                    texts.extend([str(item) for item in description if item])
                elif isinstance(description, str):
                    texts.append(description)
            return texts

        remarks_texts = collect_texts(data.get("remarks"))
        if remarks_texts:
            lines.append("Remarks: " + " | ".join(remarks_texts))
        notices_texts = collect_texts(data.get("notices"))
        if notices_texts:
            lines.append("Notices: " + " | ".join(notices_texts))

        lines.append(f"RDAP source: {lookup_url}")

        return "\n".join(lines)
    except Exception as exc:
        return f"RDAP lookup failed: {exc}"