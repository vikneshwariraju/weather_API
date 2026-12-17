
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

    # Hashed developer password
    password_hash = Column(String(255), nullable=True)

    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now()
    )


class APIKey(Base):

    __tablename__ = "api_keys"

    id = Column(Integer, primary_key=True, index=True)

    consumer_id = Column(
        Integer,
        ForeignKey("consumers.id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )

    key_hash = Column(String(64), unique=True, nullable=False)

    key_prefix = Column(String(20), nullable=False)

    # Encrypted API key, used to show the key after developer login
    encrypted_key = Column(String(500), nullable=True)

    is_active = Column(Boolean, default=True, nullable=False)

    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now()
    )

    last_used_at = Column(
        DateTime(timezone=True),
        nullable=True
    )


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


class AccessRequest(Base):

    __tablename__ = "access_requests"

    id = Column(Integer, primary_key=True, index=True)

    name = Column(String(100), nullable=False)

    email = Column(
        String(150),
        index=True,
        nullable=False
    )

    organization = Column(String(150), nullable=True)

    purpose = Column(String(500), nullable=False)

    # Hashed password collected during registration
    password_hash = Column(String(255), nullable=True)

    status = Column(
        String(20),
        default="pending",
        nullable=False
    )

    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now()
    )
