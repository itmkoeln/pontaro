"""Comprehensive hardware profiles & port-configuration templates for TP-Link Omada & MikroTik switches and EAPs."""

from __future__ import annotations

from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class SwitchPortSpec:
    port_idx: int
    label: str
    media: str  # "GE" | "2.5GE" | "10GE" | "SFP" | "SFP+" | "SFP28"
    max_speed_mbps: int
    poe_capable: bool
    poe_standard: str  # "802.3af/at" | "802.3bt" | "none"


@dataclass(frozen=True)
class OmadaSwitchProfile:
    model_key: str
    display_name: str
    unifi_model: str
    total_ports: int
    poe_budget_w: float
    ports: tuple[SwitchPortSpec, ...]
    vendor: str = "omada"
    series: str = "Omada Smart (SG2)"

    def to_dict(self) -> dict[str, object]:
        return {
            "model_key": self.model_key,
            "display_name": self.display_name,
            "vendor": self.vendor,
            "series": self.series,
            "unifi_model": self.unifi_model,
            "total_ports": self.total_ports,
            "poe_budget_w": self.poe_budget_w,
            "ports": [asdict(p) for p in self.ports],
        }


@dataclass(frozen=True)
class OmadaApProfile:
    model_key: str
    display_name: str
    unifi_model: str
    uplink_speed_mbps: int
    poe_standard: str
    max_power_w: float
    wifi_standard: str
    recommended_note: str

    def to_dict(self) -> dict[str, object]:
        return asdict(self)


def _make_ports(
    *groups: tuple[int, str, str, int, bool, str],
) -> tuple[SwitchPortSpec, ...]:
    """Build sequential SwitchPortSpec tuples from (count, label_prefix, media, speed_mbps, poe_capable, poe_std)."""
    result: list[SwitchPortSpec] = []
    idx = 1
    for count, prefix, media, speed_mbps, poe_capable, poe_std in groups:
        for _ in range(count):
            result.append(
                SwitchPortSpec(
                    port_idx=idx,
                    label=f"{prefix} {idx}" if prefix else f"Port {idx}",
                    media=media,
                    max_speed_mbps=speed_mbps,
                    poe_capable=poe_capable,
                    poe_standard=poe_std,
                )
            )
            idx += 1
    return tuple(result)


def _sw(
    model_key: str,
    display_name: str,
    unifi_model: str,
    poe_budget_w: float,
    series: str,
    ports: tuple[SwitchPortSpec, ...],
    vendor: str = "omada",
) -> OmadaSwitchProfile:
    return OmadaSwitchProfile(
        model_key=model_key,
        display_name=display_name,
        unifi_model=unifi_model,
        total_ports=len(ports),
        poe_budget_w=poe_budget_w,
        ports=ports,
        vendor=vendor,
        series=series,
    )


# ----------------------------------------------------------------------
# Complete TP-Link Omada Switch Lineup + MikroTik RouterOS Switches
# ----------------------------------------------------------------------
SWITCH_PROFILES: dict[str, OmadaSwitchProfile] = {
    # === Omada Aggregation & L3 Core (SX / SG6) ===
    "SX6632YF": _sw(
        "SX6632YF", "Omada SX6632YF (26× 10G SFP+ + 6× 25G SFP28)", "USW-Pro-Aggregation", 0.0,
        "Omada Aggregation & L3 Core (SX / SG6)",
        _make_ports((26, "SFP+", "SFP+", 10000, False, "none"), (6, "SFP28", "SFP28", 25000, False, "none")),
    ),
    "SX3032F": _sw(
        "SX3032F", "Omada SX3032F (32× 10G SFP+)", "USW-Pro-Aggregation", 0.0,
        "Omada Aggregation & L3 Core (SX / SG6)",
        _make_ports((32, "SFP+", "SFP+", 10000, False, "none")),
    ),
    "SX3016F": _sw(
        "SX3016F", "Omada SX3016F (16× 10G SFP+)", "US16XG", 0.0,
        "Omada Aggregation & L3 Core (SX / SG6)",
        _make_ports((16, "SFP+", "SFP+", 10000, False, "none")),
    ),
    "SX3008F": _sw(
        "SX3008F", "Omada SX3008F (8× 10G SFP+)", "USW-Aggregation", 0.0,
        "Omada Aggregation & L3 Core (SX / SG6)",
        _make_ports((8, "SFP+", "SFP+", 10000, False, "none")),
    ),
    "SX3206HPP": _sw(
        "SX3206HPP", "Omada SX3206HPP (4× 10G PoE++ + 2× 10G SFP+ · 200 W)", "USW-Pro-XG-8-PoE", 200.0,
        "Omada Aggregation & L3 Core (SX / SG6)",
        _make_ports((4, "10G", "10GE", 10000, True, "802.3bt"), (2, "SFP+", "SFP+", 10000, False, "none")),
    ),
    "SG6654XHP": _sw(
        "SG6654XHP", "Omada SG6654XHP (48× GbE PoE+ + 6× 10G SFP+ · 1440 W)", "USW-Pro-48-POE", 1440.0,
        "Omada Aggregation & L3 Core (SX / SG6)",
        _make_ports((48, "Port", "GE", 1000, True, "802.3af/at"), (6, "SFP+", "SFP+", 10000, False, "none")),
    ),
    "SG6654X": _sw(
        "SG6654X", "Omada SG6654X (48× GbE + 6× 10G SFP+)", "USW-Pro-48", 0.0,
        "Omada Aggregation & L3 Core (SX / SG6)",
        _make_ports((48, "Port", "GE", 1000, False, "none"), (6, "SFP+", "SFP+", 10000, False, "none")),
    ),
    "SG6428XHP": _sw(
        "SG6428XHP", "Omada SG6428XHP (24× GbE PoE+ + 4× 10G SFP+ · 720 W)", "USW-Pro-HD-24-POE", 720.0,
        "Omada Aggregation & L3 Core (SX / SG6)",
        _make_ports((24, "Port", "GE", 1000, True, "802.3af/at"), (4, "SFP+", "SFP+", 10000, False, "none")),
    ),
    "SG6428X": _sw(
        "SG6428X", "Omada SG6428X (24× GbE + 4× 10G SFP+)", "USW-Pro-HD-24", 0.0,
        "Omada Aggregation & L3 Core (SX / SG6)",
        _make_ports((24, "Port", "GE", 1000, False, "none"), (4, "SFP+", "SFP+", 10000, False, "none")),
    ),

    # === Omada L2+ Managed & 2.5G Multi-Gig (SG3) ===
    "SG3452XP": _sw(
        "SG3452XP", "Omada SG3452XP (48× GbE PoE+ + 4× 10G SFP+ · 500 W)", "USW-Pro-48-POE", 500.0,
        "Omada L2+ & 2.5G Multi-Gig (SG3)",
        _make_ports((48, "Port", "GE", 1000, True, "802.3af/at"), (4, "SFP+", "SFP+", 10000, False, "none")),
    ),
    "SG3452X": _sw(
        "SG3452X", "Omada SG3452X (48× GbE + 4× 10G SFP+)", "USW-Pro-48", 0.0,
        "Omada L2+ & 2.5G Multi-Gig (SG3)",
        _make_ports((48, "Port", "GE", 1000, False, "none"), (4, "SFP+", "SFP+", 10000, False, "none")),
    ),
    "SG3452P": _sw(
        "SG3452P", "Omada SG3452P (48× GbE PoE+ + 4× SFP · 384 W)", "USW-Pro-48-POE", 384.0,
        "Omada L2+ & 2.5G Multi-Gig (SG3)",
        _make_ports((48, "Port", "GE", 1000, True, "802.3af/at"), (4, "SFP", "SFP", 1000, False, "none")),
    ),
    "SG3452": _sw(
        "SG3452", "Omada SG3452 (48× GbE + 4× SFP)", "USW-Pro-48", 0.0,
        "Omada L2+ & 2.5G Multi-Gig (SG3)",
        _make_ports((48, "Port", "GE", 1000, False, "none"), (4, "SFP", "SFP", 1000, False, "none")),
    ),
    "SG3428XPP-M2": _sw(
        "SG3428XPP-M2", "Omada SG3428XPP-M2 (8× 2.5G PoE++ + 16× 2.5G PoE+ + 4× 10G SFP+ · 500 W)", "USW-Pro-HD-24-POE", 500.0,
        "Omada L2+ & 2.5G Multi-Gig (SG3)",
        _make_ports(
            (8, "2.5G PoE++", "2.5GE", 2500, True, "802.3bt"),
            (16, "2.5G PoE+", "2.5GE", 2500, True, "802.3af/at"),
            (4, "SFP+", "SFP+", 10000, False, "none"),
        ),
    ),
    "SG3428XMP": _sw(
        "SG3428XMP", "Omada SG3428XMP (24× GbE PoE+ + 4× 10G SFP+ · 384 W)", "USW-Pro-HD-24-POE", 384.0,
        "Omada L2+ & 2.5G Multi-Gig (SG3)",
        _make_ports((24, "Port", "GE", 1000, True, "802.3af/at"), (4, "SFP+", "SFP+", 10000, False, "none")),
    ),
    "SG3428MP": _sw(
        "SG3428MP", "TP-Link SG3428MP (24× GbE PoE+ + 4× SFP · 384 W)", "USW-Pro-HD-24-POE", 384.0,
        "Omada L2+ & 2.5G Multi-Gig (SG3)",
        _make_ports((24, "Port", "GE", 1000, True, "802.3af/at"), (4, "SFP", "SFP", 1000, False, "none")),
    ),
    "SG3428XF": _sw(
        "SG3428XF", "Omada SG3428XF (20× SFP + 4× Combo + 4× 10G SFP+)", "USW-Pro-Aggregation", 0.0,
        "Omada L2+ & 2.5G Multi-Gig (SG3)",
        _make_ports((24, "SFP", "SFP", 1000, False, "none"), (4, "SFP+", "SFP+", 10000, False, "none")),
    ),
    "SG3428X": _sw(
        "SG3428X", "Omada SG3428X (24× GbE + 4× 10G SFP+)", "USW-Pro-HD-24", 0.0,
        "Omada L2+ & 2.5G Multi-Gig (SG3)",
        _make_ports((24, "Port", "GE", 1000, False, "none"), (4, "SFP+", "SFP+", 10000, False, "none")),
    ),
    "SG3428": _sw(
        "SG3428", "Omada SG3428 (24× GbE + 4× SFP)", "USW-Pro-HD-24", 0.0,
        "Omada L2+ & 2.5G Multi-Gig (SG3)",
        _make_ports((24, "Port", "GE", 1000, False, "none"), (4, "SFP", "SFP", 1000, False, "none")),
    ),
    "SG3218XP-M2": _sw(
        "SG3218XP-M2", "Omada SG3218XP-M2 (8× 2.5G PoE+ + 8× 2.5G + 2× 10G SFP+ · 240 W)", "USW-Pro-Max-16-POE", 240.0,
        "Omada L2+ & 2.5G Multi-Gig (SG3)",
        _make_ports(
            (8, "2.5G PoE+", "2.5GE", 2500, True, "802.3af/at"),
            (8, "2.5G", "2.5GE", 2500, False, "none"),
            (2, "SFP+", "SFP+", 10000, False, "none"),
        ),
    ),
    "SG3210XHP-M2": _sw(
        "SG3210XHP-M2", "Omada SG3210XHP-M2 (8× 2.5G PoE+ + 2× 10G SFP+ · 240 W)", "US8P150", 240.0,
        "Omada L2+ & 2.5G Multi-Gig (SG3)",
        _make_ports((8, "2.5G", "2.5GE", 2500, True, "802.3af/at"), (2, "SFP+", "SFP+", 10000, False, "none")),
    ),
    "SG3210X-M2": _sw(
        "SG3210X-M2", "Omada SG3210X-M2 (8× 2.5G + 2× 10G SFP+)", "US8P150", 0.0,
        "Omada L2+ & 2.5G Multi-Gig (SG3)",
        _make_ports((8, "2.5G", "2.5GE", 2500, False, "none"), (2, "SFP+", "SFP+", 10000, False, "none")),
    ),
    "TL-SG3210": _sw(
        "TL-SG3210", "TP-Link TL-SG3210 (8× GbE + 2× SFP · Non-PoE)", "US8P150", 0.0,
        "Omada L2+ & 2.5G Multi-Gig (SG3)",
        _make_ports((8, "Port", "GE", 1000, False, "none"), (2, "SFP", "SFP", 1000, False, "none")),
    ),

    # === Omada Smart Managed (SG2) ===
    "SG2428P": _sw(
        "SG2428P", "Omada SG2428P (24× GbE PoE+ + 4× SFP · 250 W)", "USW-Pro-HD-24-POE", 250.0,
        "Omada Smart Managed (SG2)",
        _make_ports((24, "Port", "GE", 1000, True, "802.3af/at"), (4, "SFP", "SFP", 1000, False, "none")),
    ),
    "SG2218P": _sw(
        "SG2218P", "Omada SG2218P (16× GbE PoE+ + 2× SFP · 150 W)", "USW-16-POE", 150.0,
        "Omada Smart Managed (SG2)",
        _make_ports((16, "Port", "GE", 1000, True, "802.3af/at"), (2, "SFP", "SFP", 1000, False, "none")),
    ),
    "SG2218": _sw(
        "SG2218", "Omada SG2218 (16× GbE + 2× SFP · Non-PoE)", "USW-16-POE", 0.0,
        "Omada Smart Managed (SG2)",
        _make_ports((16, "Port", "GE", 1000, False, "none"), (2, "SFP", "SFP", 1000, False, "none")),
    ),
    "SG2210XMP-M2": _sw(
        "SG2210XMP-M2", "Omada SG2210XMP-M2 (8× 2.5G PoE+ + 2× 10G SFP+ · 160 W)", "US8P150", 160.0,
        "Omada Smart Managed (SG2)",
        _make_ports((8, "2.5G", "2.5GE", 2500, True, "802.3af/at"), (2, "SFP+", "SFP+", 10000, False, "none")),
    ),
    "SG2210MP": _sw(
        "SG2210MP", "Omada SG2210MP (8× GbE PoE+ + 2× SFP · 150 W)", "US8P150", 150.0,
        "Omada Smart Managed (SG2)",
        _make_ports((8, "Port", "GE", 1000, True, "802.3af/at"), (2, "SFP", "SFP", 1000, False, "none")),
    ),
    "TL-SG2210P": _sw(
        "TL-SG2210P", "TP-Link TL-SG2210P (8× GbE PoE+ + 2× SFP · 61 W)", "US8P150", 61.0,
        "Omada Smart Managed (SG2)",
        _make_ports((8, "Port", "GE", 1000, True, "802.3af/at"), (2, "SFP", "SFP", 1000, False, "none")),
    ),
    "SG2016P": _sw(
        "SG2016P", "Omada SG2016P (8× GbE PoE+ + 8× GbE · 120 W)", "USW-Lite-16-POE", 120.0,
        "Omada Smart Managed (SG2)",
        _make_ports((8, "Port", "GE", 1000, True, "802.3af/at"), (8, "Port", "GE", 1000, False, "none")),
    ),
    "TL-SG2008P": _sw(
        "TL-SG2008P", "TP-Link TL-SG2008P (4× GbE PoE+ + 4× GbE · 62 W)", "US8P60", 62.0,
        "Omada Smart Managed (SG2)",
        _make_ports((4, "Port", "GE", 1000, True, "802.3af/at"), (4, "Port", "GE", 1000, False, "none")),
    ),
    "SG2008": _sw(
        "SG2008", "Omada SG2008 (8× GbE · Non-PoE)", "US8", 0.0,
        "Omada Smart Managed (SG2)",
        _make_ports((8, "Port", "GE", 1000, False, "none")),
    ),
    "SG2005P-PD": _sw(
        "SG2005P-PD", "Omada SG2005P-PD (1× PoE++ In + 4× GbE PoE+ Out · 64 W)", "USW-Flex", 64.0,
        "Omada Smart Managed (SG2)",
        _make_ports((4, "Port", "GE", 1000, True, "802.3af/at"), (1, "PoE-In", "GE", 1000, False, "none")),
    ),

    # === Omada Easy Managed / Agile (ES2) ===
    "ES228GMP": _sw(
        "ES228GMP", "Omada ES228GMP (24× GbE PoE+ + 2× GbE + 2× SFP · 384 W)", "USW-Pro-HD-24-POE", 384.0,
        "Omada Easy Managed (ES2)",
        _make_ports((24, "Port", "GE", 1000, True, "802.3af/at"), (2, "Port", "GE", 1000, False, "none"), (2, "SFP", "SFP", 1000, False, "none")),
    ),
    "ES220GMP": _sw(
        "ES220GMP", "Omada ES220GMP (16× GbE PoE+ + 2× GbE + 2× SFP · 250 W)", "USW-24-POE", 250.0,
        "Omada Easy Managed (ES2)",
        _make_ports((16, "Port", "GE", 1000, True, "802.3af/at"), (2, "Port", "GE", 1000, False, "none"), (2, "SFP", "SFP", 1000, False, "none")),
    ),
    "ES210GMP": _sw(
        "ES210GMP", "Omada ES210GMP (8× GbE PoE+ + 1× GbE + 1× SFP · 123 W)", "US8P150", 123.0,
        "Omada Easy Managed (ES2)",
        _make_ports((8, "Port", "GE", 1000, True, "802.3af/at"), (1, "Port", "GE", 1000, False, "none"), (1, "SFP", "SFP", 1000, False, "none")),
    ),
    "ES208G": _sw(
        "ES208G", "Omada ES208G (8× GbE · Non-PoE)", "US8", 0.0,
        "Omada Easy Managed (ES2)",
        _make_ports((8, "Port", "GE", 1000, False, "none")),
    ),
    "ES206XPP-M2": _sw(
        "ES206XPP-M2", "Omada ES206XPP-M2 (4× 2.5G PoE++ + 2× 10G SFP+ · 120 W)", "USW-Ultra", 120.0,
        "Omada Easy Managed (ES2)",
        _make_ports((4, "2.5G", "2.5GE", 2500, True, "802.3bt"), (2, "SFP+", "SFP+", 10000, False, "none")),
    ),
    "ES205GP": _sw(
        "ES205GP", "Omada ES205GP (4× GbE PoE+ + 1× GbE · 65 W)", "USW-Flex", 65.0,
        "Omada Easy Managed (ES2)",
        _make_ports((4, "Port", "GE", 1000, True, "802.3af/at"), (1, "Port", "GE", 1000, False, "none")),
    ),
    "ES205G": _sw(
        "ES205G", "Omada ES205G (5× GbE · Non-PoE)", "USW-Flex-Mini", 0.0,
        "Omada Easy Managed (ES2)",
        _make_ports((5, "Port", "GE", 1000, False, "none")),
    ),

    # === MikroTik RouterOS Switches ===
    "CRS326-24G-2S+RM": _sw(
        "CRS326-24G-2S+RM", "MikroTik CRS326-24G-2S+RM (24× GbE + 2× 10G SFP+ · Non-PoE)", "USW-Pro-24", 0.0,
        "MikroTik RouterOS",
        tuple(
            [SwitchPortSpec(i, f"ether{i}", "GE", 1000, False, "none") for i in range(1, 25)]
            + [
                SwitchPortSpec(25, "sfp-sfpplus1", "SFP+", 10000, False, "none"),
                SwitchPortSpec(26, "sfp-sfpplus2", "SFP+", 10000, False, "none"),
            ]
        ),
        vendor="mikrotik",
    ),
    "CRS317-1G-16S+RM": _sw(
        "CRS317-1G-16S+RM", "MikroTik CRS317-1G-16S+RM (1× GbE + 16× 10G SFP+ · Non-PoE)", "USW-Pro-Aggregation", 0.0,
        "MikroTik RouterOS",
        tuple(
            [SwitchPortSpec(1, "ether1", "GE", 1000, False, "none")]
            + [SwitchPortSpec(i + 1, f"sfp-sfpplus{i}", "SFP+", 10000, False, "none") for i in range(1, 17)]
        ),
        vendor="mikrotik",
    ),
    "CRS312-4C+8XG-RM": _sw(
        "CRS312-4C+8XG-RM", "MikroTik CRS312-4C+8XG-RM (8× 10G RJ45 + 4× 10G Combo + 1× 1G Mgmt)", "US16XG", 0.0,
        "MikroTik RouterOS",
        tuple(
            [SwitchPortSpec(i, f"ether{i}", "10GE", 10000, False, "none") for i in range(1, 9)]
            + [SwitchPortSpec(8 + i, f"combo{i}", "SFP+", 10000, False, "none") for i in range(1, 5)]
            + [SwitchPortSpec(13, "ether9 (Mgmt)", "GE", 1000, False, "none")]
        ),
        vendor="mikrotik",
    ),
    "CRS305-1G-4S+": _sw(
        "CRS305-1G-4S+", "MikroTik CRS305-1G-4S+IN (1× GbE + 4× 10G SFP+ · Non-PoE)", "USW-Aggregation", 0.0,
        "MikroTik RouterOS",
        tuple(
            [SwitchPortSpec(1, "ether1", "GE", 1000, False, "none")]
            + [SwitchPortSpec(i + 1, f"sfp-sfpplus{i}", "SFP+", 10000, False, "none") for i in range(1, 5)]
        ),
        vendor="mikrotik",
    ),
}

AP_PROFILES: dict[str, OmadaApProfile] = {
    # === Omada Ceiling Mount — Wi-Fi 7 ===
    "EAP783": OmadaApProfile(
        "EAP783", "Omada EAP783 (BE19000 Wi-Fi 7 · 2× 10G · PoE++ 39.2 W)", "U7-Pro-Max",
        10000, "802.3bt (PoE++)", 39.2, "Wi-Fi 7 Tri-Band (2.4 / 5 / 6 GHz)",
        "Flaggschiff Wi-Fi 7 AP mit 2× 10G-Ports. Benötigt PoE++ (802.3bt, 39.2 W).",
    ),
    "EAP773": OmadaApProfile(
        "EAP773", "Omada EAP773 (BE9300 Wi-Fi 7 · 10G · PoE++ 24.3 W)", "U7-Pro-Max",
        10000, "802.3bt (PoE++)", 24.3, "Wi-Fi 7 Tri-Band (2.4 / 5 / 6 GHz)",
        "10G-Port & PoE++ (802.3bt, 24.3 W max). Läuft auch an 802.3at PoE+ / 1G-Port, ggf. mit reduzierter 6-GHz-Leistung.",
    ),
    "EAP772": OmadaApProfile(
        "EAP772", "Omada EAP772 (BE9300 Wi-Fi 7 · 2.5G · PoE+ 20.5 W)", "U7-Pro",
        2500, "802.3at (PoE+)", 20.5, "Wi-Fi 7 Tri-Band (2.4 / 5 / 6 GHz)",
        "Tri-Band Wi-Fi 7 mit 2.5G-Uplink und PoE+ (802.3at).",
    ),
    "EAP723": OmadaApProfile(
        "EAP723", "Omada EAP723 (BE3600 Wi-Fi 7 · 2.5G · PoE+ 16.5 W)", "U7-Lite",
        2500, "802.3at (PoE+)", 16.5, "Wi-Fi 7 Dual-Band (2.4 / 5 GHz)",
        "Einstiegs-Wi-Fi-7 Decken-AP mit 2.5G-Port und PoE+.",
    ),
    # === Omada Ceiling Mount — Wi-Fi 6E / 6 ===
    "EAP690E HD": OmadaApProfile(
        "EAP690E HD", "Omada EAP690E HD (AXE11000 Wi-Fi 6E · 10G · PoE++ 36.5 W)", "U6-Enterprise",
        10000, "802.3bt (PoE++)", 36.5, "Wi-Fi 6E Quad-Band",
        "High-Density Wi-Fi 6E AP mit 10G-Uplink und PoE++ (802.3bt).",
    ),
    "EAP683 UR": OmadaApProfile(
        "EAP683 UR", "Omada EAP683 UR (AX6000 Wi-Fi 6 · 2.5G · PoE+ 18.5 W)", "U6-LR",
        2500, "802.3at (PoE+)", 18.5, "Wi-Fi 6 Dual-Band (4×4)",
        "Ultra-Range AX6000 Decken-AP mit 2.5G-Uplink.",
    ),
    "EAP683 LR": OmadaApProfile(
        "EAP683 LR", "Omada EAP683 LR (AX6000 Wi-Fi 6 · 2.5G · PoE+ 18.5 W)", "U6-LR",
        2500, "802.3at (PoE+)", 18.5, "Wi-Fi 6 Dual-Band (4×4)",
        "Long-Range AX6000 Decken-AP mit 2.5G-Uplink.",
    ),
    "EAP673": OmadaApProfile(
        "EAP673", "Omada EAP673 (AX5400 Wi-Fi 6 · 2.5G · PoE+ 18.1 W)", "U6-Pro",
        2500, "802.3at (PoE+)", 18.1, "Wi-Fi 6 Dual-Band",
        "AX5400 Decken-AP mit 2.5G-Port (ohne Netzteil).",
    ),
    "EAP670": OmadaApProfile(
        "EAP670", "Omada EAP670 (AX5400 Wi-Fi 6 · 2.5G · PoE+ 18.1 W)", "U6-Pro",
        2500, "802.3at (PoE+)", 18.1, "Wi-Fi 6 Dual-Band",
        "AX5400 Decken-AP mit 2.5G-Port und 160 MHz Kanalbreite.",
    ),
    "EAP660 HD": OmadaApProfile(
        "EAP660 HD", "Omada EAP660 HD (AX3600 Wi-Fi 6 · 2.5G · PoE+ 21.5 W)", "U6-Enterprise",
        2500, "802.3at (PoE+)", 21.5, "Wi-Fi 6 Dual-Band (4×4 MU-MIMO)",
        "High-Density 4×4 AX3600 AP mit 2.5G-Uplink.",
    ),
    "EAP653": OmadaApProfile(
        "EAP653", "Omada EAP653 (AX3000 Slim Wi-Fi 6 · 1G · PoE+ 13.5 W)", "U6-Pro",
        1000, "802.3at (PoE+)", 13.5, "Wi-Fi 6 Dual-Band",
        "Ultraschlanker AX3000 Decken-AP mit 1G-Uplink.",
    ),
    "EAP650": OmadaApProfile(
        "EAP650", "Omada EAP650 (AX3000 Slim Wi-Fi 6 · 1G · PoE+ 13.5 W)", "U6-Pro",
        1000, "802.3at (PoE+)", 13.5, "Wi-Fi 6 Dual-Band",
        "Ultraschlanker AX3000 Decken-AP mit 160 MHz Kanalbreite.",
    ),
    "EAP620 HD": OmadaApProfile(
        "EAP620 HD", "Omada EAP620 HD (AX1800 Wi-Fi 6 · 1G · PoE+ 12.8 W)", "U6-Pro",
        1000, "802.3at (PoE+)", 12.8, "Wi-Fi 6 Dual-Band (2×2 MU-MIMO)",
        "High-Density AX1800 Decken-AP.",
    ),
    "EAP613": OmadaApProfile(
        "EAP613", "Omada EAP613 (AX1800 Slim Wi-Fi 6 · 1G · PoE+ 11.0 W)", "U6-Lite",
        1000, "802.3at (PoE+)", 11.0, "Wi-Fi 6 Dual-Band (2×2)",
        "Sparsamer AX1800 Decken-AP (ohne Netzteil).",
    ),
    "EAP610": OmadaApProfile(
        "EAP610", "Omada EAP610 (AX1800 Wi-Fi 6 · 1G · PoE+ 11.0 W)", "U6-Lite",
        1000, "802.3at (PoE+)", 11.0, "Wi-Fi 6 Dual-Band (2×2 MU-MIMO)",
        "Sparsamer Wi-Fi-6-AP (11 W max).",
    ),
    # === Omada Ceiling Mount — Wi-Fi 5 ===
    "EAP265 HD": OmadaApProfile(
        "EAP265 HD", "Omada EAP265 HD (AC1750 Wi-Fi 5 · 1G · PoE+ 12.3 W)", "UAP-AC-PRO",
        1000, "802.3af/at", 12.3, "Wi-Fi 5 Dual-Band (3×3)",
        "High-Density Wi-Fi 5 Decken-AP.",
    ),
    "EAP245": OmadaApProfile(
        "EAP245", "Omada EAP245 (AC1750 Wi-Fi 5 · 1G · PoE+ 12.3 W)", "UAP-AC-PRO",
        1000, "802.3af/at", 12.3, "Wi-Fi 5 Dual-Band (3×3)",
        "Bewährter AC1750 Decken-AP mit 2× GbE.",
    ),
    "EAP225": OmadaApProfile(
        "EAP225", "Omada EAP225 (AC1350 Wi-Fi 5 · 1G · PoE 10.5 W)", "UAP-AC-LITE",
        1000, "802.3af/at", 10.5, "Wi-Fi 5 Dual-Band",
        "Kompakter AC1350 Decken-AP.",
    ),
    # === Omada Wall Plate — Wi-Fi 7 / 6 / 5 ===
    "EAP725-Wall": OmadaApProfile(
        "EAP725-Wall", "Omada EAP725-Wall (BE5000 Wi-Fi 7 Wall · 2.5G · PoE++ 22.0 W)", "U7-Pro-Wall",
        2500, "802.3bt (PoE++)", 22.0, "Wi-Fi 7 Dual-Band Wall Plate",
        "Unterputz Wi-Fi 7 AP mit 2.5G-Uplink und Downlink-Ports (inkl. PoE-Passthrough).",
    ),
    "EAP655-Wall": OmadaApProfile(
        "EAP655-Wall", "Omada EAP655-Wall (AX3000 Wi-Fi 6 Wall · 1G · PoE+ 13.0 W)", "U6-IW",
        1000, "802.3at (PoE+)", 13.0, "Wi-Fi 6 Dual-Band Wall Plate",
        "Unterputz AX3000 AP mit 3× GbE Downlink (1× PoE-Passthrough).",
    ),
    "EAP650-Wall": OmadaApProfile(
        "EAP650-Wall", "Omada EAP650-Wall (AX3000 Wi-Fi 6 Wall · 1G · PoE+ 11.5 W)", "U6-IW",
        1000, "802.3at (PoE+)", 11.5, "Wi-Fi 6 Dual-Band Wall Plate",
        "Schlanker EU-Unterputz AX3000 AP mit 1× GbE Downlink.",
    ),
    "EAP615-Wall": OmadaApProfile(
        "EAP615-Wall", "Omada EAP615-Wall / WE (AX1800 Wi-Fi 6 Wall · 1G · PoE+ 10.0 W)", "U6-IW",
        1000, "802.3at (PoE+)", 10.0, "Wi-Fi 6 Dual-Band Wall Plate",
        "Unterputz AX1800 AP mit 3× GbE Downlink (1× PoE-Passthrough).",
    ),
    "EAP235-Wall": OmadaApProfile(
        "EAP235-Wall", "Omada EAP235-Wall (AC1200 Wi-Fi 5 Wall · 1G · PoE+ 9.8 W)", "UAP-AC-IW",
        1000, "802.3af/at", 9.8, "Wi-Fi 5 Dual-Band Wall Plate",
        "Unterputz AC1200 AP mit 3× GbE Downlink (1× PoE-Passthrough).",
    ),
    "EAP225-Wall": OmadaApProfile(
        "EAP225-Wall", "Omada EAP225-Wall (AC1200 Wi-Fi 5 Wall · 1G · PoE+ 9.8 W)", "UAP-AC-IW",
        1000, "802.3af/at", 9.8, "Wi-Fi 5 Dual-Band Wall Plate",
        "Unterputz AC1200 AP mit 3× Downlink-Ports.",
    ),
}


# Pre-sorted longest-first so 'SG3428XPP-M2' matches before 'SG3428X' or 'SG3428'
_SORTED_SWITCH_MATCHERS: tuple[tuple[str, OmadaSwitchProfile], ...] = tuple(
    sorted(
        ((k.upper().replace("-", "").replace("TL", ""), v) for k, v in SWITCH_PROFILES.items()),
        key=lambda item: len(item[0]),
        reverse=True,
    )
)

_SORTED_AP_MATCHERS: tuple[tuple[str, OmadaApProfile], ...] = tuple(
    sorted(
        [
            *((k.upper().replace(" ", "").replace("-", ""), v) for k, v in AP_PROFILES.items()),
            ("EAP615WE", AP_PROFILES["EAP615-Wall"]),
        ],
        key=lambda item: len(item[0]),
        reverse=True,
    )
)


def match_switch_profile(raw_model: str | None) -> OmadaSwitchProfile | None:
    if not raw_model:
        return None
    norm = raw_model.upper().replace(" ", "").replace("-", "")
    for clean_key, profile in _SORTED_SWITCH_MATCHERS:
        if clean_key in norm:
            return profile
    return None


def match_ap_profile(raw_model: str | None) -> OmadaApProfile | None:
    if not raw_model:
        return None
    norm = raw_model.upper().replace(" ", "").replace("-", "")
    for clean_key, profile in _SORTED_AP_MATCHERS:
        if clean_key in norm:
            return profile
    return None


def validate_port_plan(
    profile: OmadaSwitchProfile,
    port_configs: list[dict[str, object]],
) -> dict[str, object]:
    """Validate PoE capability and total PoE budget for a switch port configuration plan."""
    spec_by_idx = {p.port_idx: p for p in profile.ports}
    errors: list[str] = []
    warnings: list[str] = []
    estimated_poe_w = 0.0

    for item in port_configs:
        idx = int(item.get("port_idx", 0))
        spec = spec_by_idx.get(idx)
        if spec is None:
            errors.append(f"Port {idx} existiert auf {profile.model_key} nicht (1–{profile.total_ports}).")
            continue

        poe_enabled = bool(item.get("poe_enable", False))
        preset = str(item.get("preset") or "")
        if poe_enabled and not spec.poe_capable:
            errors.append(
                f"{spec.label} auf {profile.model_key} unterstützt kein PoE (nur Ports mit 802.3af/at/bt)."
            )
            continue

        if poe_enabled:
            ap_prof = match_ap_profile(preset)
            if ap_prof:
                estimated_poe_w += ap_prof.max_power_w
                if ap_prof.uplink_speed_mbps > spec.max_speed_mbps:
                    ap_gbps = ap_prof.uplink_speed_mbps / 1000
                    sw_gbps = spec.max_speed_mbps / 1000
                    warnings.append(
                        f"{spec.label}: {ap_prof.model_key} unterstützt {ap_gbps:g}G, {profile.model_key} liefert max. {sw_gbps:g}G (läuft stabil mit {sw_gbps:g}G)."
                    )
                if "802.3bt" in ap_prof.poe_standard and "802.3bt" not in spec.poe_standard:
                    warnings.append(
                        f"{spec.label}: {ap_prof.model_key} empfiehlt PoE++ (802.3bt, {ap_prof.max_power_w} W) — {profile.model_key} bietet {spec.poe_standard} (ggf. reduzierte 6-GHz-Leistung)."
                    )
            else:
                estimated_poe_w += float(item.get("estimated_poe_w") or 15.4)

    if estimated_poe_w > profile.poe_budget_w:
        errors.append(
            f"PoE-Budget überschritten: {estimated_poe_w:.1f} W geschätzt > {profile.poe_budget_w:.1f} W Limit ({profile.model_key})."
        )
    elif profile.poe_budget_w > 0 and estimated_poe_w > profile.poe_budget_w * 0.85:
        warnings.append(
            f"PoE-Auslastung hoch: {estimated_poe_w:.1f} W / {profile.poe_budget_w:.1f} W (>85 %)."
        )

    return {
        "valid": len(errors) == 0,
        "estimated_poe_w": round(estimated_poe_w, 1),
        "poe_budget_w": profile.poe_budget_w,
        "errors": errors,
        "warnings": warnings,
    }
