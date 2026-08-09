# ADR-0001: Use Clean Architecture inside a modular monolith

- Status: Accepted
- Date: 2026-08-09

## Context

The first release is a small learning project deployed to a memory-constrained
free container. Splitting it into networked microservices would add deployment,
observability, consistency, and failure complexity without a product need.
However, directly coupling routes to Gemini, Redis, and SQLAlchemy would make the
important behavior difficult to test and vendors difficult to replace.

## Decision

Deploy one modular service, but organize it around clean-architecture boundaries:
domain, application, ports, infrastructure adapters, and presentation.
Dependencies point toward the domain. External systems are accessed only through
interfaces owned by the core.

## Consequences

- Application logic can be tested without network services.
- Vendor and framework details remain replaceable.
- The project demonstrates dependency inversion without pretending that every
  internal boundary needs a separate deployment.
- Additional interfaces and mapping code are accepted where they protect a real
  boundary; purely ceremonial abstractions should be avoided.

## Alternatives considered

- Route-centric FastAPI structure: initially faster, but couples business rules
  to the framework and adapters.
- Multiple deployed microservices: rejected for v1 because it adds operational
  cost and failure modes without independent scaling needs.

