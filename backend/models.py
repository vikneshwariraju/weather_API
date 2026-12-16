
from sqlalchemy import (
    Column,
    Integer,
    String,
    DateTime,
    Boolean,
    ForeignKey
)

from sqlalchemy.sql import func

from database import Base


# --------------------------------
# CONSUMER TABLE
# --------------------------------

class Consumer(Base):

    __tablename__ = "consumers"

    id = Column(Integer, primary_key=True, index=True)

    name = Column(String(100), nullable=False)

    email = Column(
        String(150),
        unique=True,
        index=True,
        nullable=False
    )

    organization = Column(String(150), nullable=True)

    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now()
    )


# --------------------------------
# API KEY TABLE
# --------------------------------

class APIKey(Base):

    __tablename__ = "api_keys"

    id = Column(Integer, primary_key=True, index=True)

    consumer_id = Column(
        Integer,
        ForeignKey("consumers.id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )

    key_hash = Column(
        String(64),
        unique=True,
        nullable=False
    )

    key_prefix = Column(
        String(20),
        nullable=False
    )

    is_active = Column(
        Boolean,
        default=True,
        nullable=False
    )

    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now()
    )

    last_used_at = Column(
        DateTime(timezone=True),
        nullable=True
    )


# --------------------------------
# API USAGE TABLE
# --------------------------------

class APIUsage(Base):

    __tablename__ = "api_usage"

    id = Column(Integer, primary_key=True, index=True)

    consumer_id = Column(
        Integer,
        ForeignKey("consumers.id"),
        nullable=False,
        index=True
    )

    api_key_id = Column(
        Integer,
        ForeignKey("api_keys.id"),
        nullable=False,
        index=True
    )

    endpoint = Column(String(200), nullable=False)

    method = Column(String(10), nullable=False)

    status_code = Column(Integer, nullable=False)

    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now()
    )
