"""Synthetic scenario presets: a distribution network and a first blueprint version.

Every preset uses the demonstration families and the demonstration sitting.
Place names are towns and regions, hall names are generic and every candidate
count is invented.
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal, get_args

from antibocor.compiler.structured import structured_blueprint
from antibocor.compiler.fixtures import MARKS, OBJECTIVES, demo_batches, demo_blueprint, demo_sites
from antibocor.domain.models import Batch, BilingualText, BlueprintContent, BlueprintSection, BlueprintSlot, Centre, StorageSite
from antibocor.domain.network import Network
from antibocor.scenarios.generator import NetworkGenerator, generate_network

PresetId = Literal["quick", "school", "state", "national", "booklet", "structured"]


@dataclass(frozen=True)
class Preset:
    name: str
    description: str
    network: Callable[[], Network]
    blueprint: Callable[[], BlueprintContent]


def _blueprint(paper_code: str, **policy) -> Callable[[], BlueprintContent]:
    def build() -> BlueprintContent:
        blueprint = demo_blueprint()
        sitting = blueprint.sitting.model_copy(update={"paper_code": paper_code})
        return BlueprintContent.model_validate({**blueprint.model_dump(exclude={"version"}), "sitting": sitting.model_dump(), **policy})
    return build


def _booklet_blueprint() -> BlueprintContent:
    """A synthetic paper with two multiple-choice and three numeric questions per objective."""
    base = _blueprint("MATH-BOOKLET-1", reserve_count=1)()
    sections = [
        BlueprintSection(id="A", title=BilingualText(ms="Bahagian A", en="Section A"),
                         slots=[BlueprintSlot(objective_id=o.id, marks=MARKS[o.id], count=2, kind="multiple_choice") for o in OBJECTIVES]),
        BlueprintSection(id="B", title=BilingualText(ms="Bahagian B", en="Section B"),
                         slots=[BlueprintSlot(objective_id=o.id, marks=MARKS[o.id], count=3, kind="numeric") for o in OBJECTIVES]),
    ]
    return BlueprintContent.model_validate({**base.model_dump(), "id": "synthetic-booklet", "sections": sections,
        "title": {"ms": "Matematik: Buku Soalan Sintetik", "en": "Mathematics: Synthetic Question Booklet"},
        "total_marks": 5 * sum(MARKS.values())})


def _batch(id: str, name: str, site: str, centres: list[tuple[str, str, int]]) -> Batch:
    return Batch(id=id, name=name, storage_site_id=site, centres=[Centre(id=c, name=n, candidate_count=count) for c, n, count in centres])


def _quick() -> Network:
    return Network(storage_sites=demo_sites(), batches=demo_batches())


def _school() -> Network:
    return Network(
        storage_sites=[StorageSite(id="vault-school", name="School strongroom", kind="vault", region="Kampar"),
                       StorageSite(id="store-district-reserve", name="District reserve store", kind="reserve_store", region="Kampar")],
        batches=[
            _batch("batch-north-wing", "North wing halls", "vault-school", [("hall-1", "Hall 1", 110), ("hall-2", "Hall 2", 95)]),
            _batch("batch-south-wing", "South wing halls", "vault-school", [("hall-3", "Hall 3", 120), ("hall-4", "Hall 4", 95)]),
        ],
    )


def _state() -> Network:
    return Network(
        storage_sites=[
            StorageSite(id="vault-johor-bahru", name="Johor Bahru district vault", kind="vault", region="Johor Bahru"),
            StorageSite(id="vault-muar", name="Muar district vault", kind="vault", region="Muar"),
            StorageSite(id="vault-kluang", name="Kluang district vault", kind="vault", region="Kluang"),
            StorageSite(id="store-johor-reserve", name="State reserve store", kind="reserve_store", region="Kota Iskandar"),
        ],
        batches=[
            _batch("batch-jb-east", "Johor Bahru east", "vault-johor-bahru",
                   [("jb-pasir-gudang", "Pasir Gudang hall", 720), ("jb-masai", "Masai hall", 640), ("jb-tebrau", "Tebrau hall", 800)]),
            _batch("batch-jb-west", "Johor Bahru west", "vault-johor-bahru",
                   [("jb-skudai", "Skudai hall", 880), ("jb-gelang-patah", "Gelang Patah hall", 540), ("jb-nusajaya", "Nusajaya hall", 600)]),
            _batch("batch-muar-town", "Muar town", "vault-muar", [("muar-bandar", "Bandar Maharani hall", 820), ("muar-parit-jawa", "Parit Jawa hall", 520)]),
            _batch("batch-muar-rural", "Muar rural", "vault-muar", [("muar-bukit-pasir", "Bukit Pasir hall", 480), ("muar-pagoh", "Pagoh hall", 560),
                                                                     ("muar-lenga", "Lenga hall", 420)]),
            _batch("batch-kluang", "Kluang", "vault-kluang", [("kluang-town", "Kluang town hall", 960), ("kluang-simpang-renggam", "Simpang Renggam hall", 620),
                                                              ("kluang-paloh", "Paloh hall", 440)]),
        ],
    )


def _national() -> Network:
    regions = [
        ("north", "Northern", "Penang", [("batch-north-1", "Penang", [("Butterworth", 2100), ("Bukit Mertajam", 1900), ("George Town", 2300)]),
                                         ("batch-north-2", "Kedah", [("Alor Setar", 2000), ("Sungai Petani", 2200), ("Kulim", 1700)])]),
        ("central", "Central", "Selangor", [("batch-central-1", "Klang Valley", [("Petaling Jaya", 3100), ("Subang Jaya", 2400), ("Kajang", 2200)]),
                                            ("batch-central-2", "Selangor coast", [("Klang", 2300), ("Kuala Selangor", 1500), ("Banting", 1600)])]),
        ("south", "Southern", "Johor", [("batch-south-1", "Johor", [("Johor Bahru", 3000), ("Batu Pahat", 1900), ("Muar", 1800)]),
                                        ("batch-south-2", "Melaka", [("Melaka", 2100), ("Alor Gajah", 1400), ("Jasin", 1300)])]),
        ("east", "East Coast", "Pahang", [("batch-east-1", "Pahang and Terengganu", [("Kuantan", 2200), ("Kuala Terengganu", 2000), ("Temerloh", 1600)]),
                                          ("batch-east-2", "Kelantan", [("Kota Bharu", 2900), ("Pasir Mas", 1500), ("Tanah Merah", 1300)])]),
        ("sabah", "Sabah", "Sabah", [("batch-sabah", "Sabah", [("Kota Kinabalu", 2300), ("Sandakan", 1800), ("Tawau", 1700)])]),
        ("sarawak", "Sarawak", "Sarawak", [("batch-sarawak", "Sarawak", [("Kuching", 2400), ("Sibu", 1800), ("Miri", 1700)])]),
    ]
    sites = [StorageSite(id=f"vault-{key}", name=f"{label} regional vault", kind="vault", region=region) for key, label, region, _ in regions]
    sites.append(StorageSite(id="store-national-reserve", name="National reserve store", kind="reserve_store", region="Putrajaya"))
    batches = [_batch(batch_id, name, f"vault-{key}", [(f"{batch_id.removeprefix('batch-')}-{i}", f"{town} examination hall", count) for i, (town, count) in enumerate(centres, 1)])
               for key, _, _, region_batches in regions for batch_id, name, centres in region_batches]
    return Network(storage_sites=sites, batches=batches)


PRESETS: dict[str, Preset] = {
    "quick": Preset("Quick demonstration", "Synthetic: three state vaults, three batches and 3,560 candidates.", _quick, _blueprint("MATH-DEMO-2")),
    "school": Preset("School", "Synthetic: one school strongroom supplying two batches of exam halls, 420 candidates.", _school,
                     _blueprint("MATH-SCH-1", reserve_count=1)),
    "state": Preset("State", "Synthetic: three district vaults, five batches and 9,000 candidates.", _state, _blueprint("MATH-STATE-1", reserve_count=1)),
    "national": Preset("National", "Synthetic: six regional vaults, ten batches and 60,000 candidates; papers may share one question family.", _national,
                       _blueprint("MATH-NAT-1", reserve_count=2, max_shared_families=1)),
    "booklet": Preset("20-question booklet", "Synthetic: two batches, one reserve, and a 20-question mathematics booklet.",
                      _school, _booklet_blueprint),
    "structured": Preset("Structured questions", "Synthetic: two batches, one reserve, and three-part questions over a table or bar chart.", _school, structured_blueprint),
}
assert set(PRESETS) == set(get_args(PresetId))


def seed_content(preset: str, params: dict | None) -> tuple[Network, BlueprintContent]:
    """A scenario's starting network and blueprint; a generated scenario rebuilds its network from the stored parameters."""
    if preset == "generated":
        return generate_network(NetworkGenerator.model_validate(params)), PRESETS["quick"].blueprint()
    return PRESETS[preset].network(), PRESETS[preset].blueprint()
