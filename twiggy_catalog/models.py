"""Catalogue only. All prices are integer INR, as supplied in v1."""
from sqlalchemy import CheckConstraint, ForeignKey, Index, event, create_engine, URL
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


class Restaurant(Base):
    __tablename__ = "restaurants"
    id: Mapped[str] = mapped_column(primary_key=True)
    name: Mapped[str]
    city: Mapped[str]
    cuisine: Mapped[str]
    # Untrusted text, excluded from default ORM fetches and tool output.
    description: Mapped[str] = mapped_column(deferred=True, deferred_raiseload=True)
    lat: Mapped[float]
    lng: Mapped[float]
    rating: Mapped[float]
    open_hours: Mapped[str]
    is_open: Mapped[bool]
    price_band: Mapped[int]
    dishes: Mapped[list["Dish"]] = relationship(back_populates="restaurant", lazy="raise")
    __table_args__ = (
        CheckConstraint("lat BETWEEN -90 AND 90 AND lng BETWEEN -180 AND 180"),
        CheckConstraint("rating BETWEEN 0 AND 5 AND price_band BETWEEN 1 AND 4"),
        Index("ix_city_open_cuisine", "city", "is_open", "cuisine"),
    )


class Dish(Base):
    __tablename__ = "dishes"
    id: Mapped[str] = mapped_column(primary_key=True)
    restaurant_id: Mapped[str] = mapped_column(ForeignKey("restaurants.id"))
    name: Mapped[str]
    veg_type: Mapped[str]
    jain_friendly: Mapped[bool]
    spice_level: Mapped[int]
    price: Mapped[int]
    prep_minutes: Mapped[int]
    rating: Mapped[float]
    restaurant: Mapped[Restaurant] = relationship(back_populates="dishes", lazy="raise")
    allergens: Mapped[list["DishAllergen"]] = relationship(lazy="raise")
    __table_args__ = (
        CheckConstraint("veg_type IN ('veg','egg','nonveg')"),
        CheckConstraint("price >= 0 AND prep_minutes >= 0 AND rating BETWEEN 0 AND 5"),
        CheckConstraint("spice_level BETWEEN 0 AND 5"),
        Index("ix_menu_diet_price", "restaurant_id", "veg_type", "price"),
    )


class DishAllergen(Base):
    __tablename__ = "dish_allergens"
    dish_id: Mapped[str] = mapped_column(ForeignKey("dishes.id"), primary_key=True)
    allergen: Mapped[str] = mapped_column(primary_key=True)
    __table_args__ = (Index("ix_allergen_dish", "allergen", "dish_id"),)


def engine_for(path):
    engine = create_engine(URL.create("sqlite", database=str(path)))

    @event.listens_for(engine, "connect")
    def enforce_keys(connection, _):
        connection.execute("PRAGMA foreign_keys=ON")

    return engine
