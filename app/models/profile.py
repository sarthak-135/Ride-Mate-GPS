"""Data models representing database entities."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime


@dataclass
class Profile:
    id: str
    display_name: str
    avatar_url: str | None = None
    vehicle_type: str = "bike"  # bike or car
    vehicle_name: str | None = None
    total_rides: int = 0
    total_distance_m: float = 0.0
    created_at: datetime | None = None

    @classmethod
    def from_dict(cls, data: dict) -> Profile:
        created = data.get("created_at")
        if isinstance(created, str):
            try:
                created = datetime.fromisoformat(created.replace("Z", "+00:00"))
            except ValueError:
                created = None

        return cls(
            id=data["id"],
            display_name=data.get("display_name", "Rider"),
            avatar_url=data.get("avatar_url"),
            vehicle_type=data.get("vehicle_type", "bike"),
            vehicle_name=data.get("vehicle_name"),
            total_rides=int(data.get("total_rides", 0)),
            total_distance_m=float(data.get("total_distance_m", 0.0)),
            created_at=created,
        )

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "display_name": self.display_name,
            "avatar_url": self.avatar_url,
            "vehicle_type": self.vehicle_type,
            "vehicle_name": self.vehicle_name,
            "total_rides": int(self.total_rides),
            # Postgres column is bigint — a float like 0.0 is rejected.
            "total_distance_m": int(self.total_distance_m),
        }
