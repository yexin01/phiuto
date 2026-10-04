"""The route table (architecture plan §5 rule 2; moved from ``server._Routes``).

Routes are declared at module level and registered on every app ``create_app`` builds — directly, with
``add_api_route``, never through ``include_router``: FastAPI 0.141 hides an included router behind one
``_IncludedRouter`` entry, and the cross-tenant test (``tests/test_isolation.py``) walks ``app.routes`` so that a
new route with an id in its path cannot be forgotten. A route that is not listed there cannot be checked.

``Routes(dependencies=[...])`` gives every route of the table the same dependencies — the public routes' one
gate (``deps.public_only``) — so no handler tests a mode for itself."""

from __future__ import annotations

from typing import Any, Callable, Sequence

from fastapi import FastAPI

Endpoint = Callable[..., Any]


class Routes:
    def __init__(self, dependencies: Sequence[Any] | None = None) -> None:
        self.dependencies = list(dependencies or ())
        self.table: list[tuple[str, str, Endpoint, dict[str, Any]]] = []

    def _declare(self, method: str, path: str, route_kwargs: dict[str, Any]) -> Callable[[Endpoint], Endpoint]:
        def register(endpoint: Endpoint) -> Endpoint:
            self.table.append((method, path, endpoint, route_kwargs))
            return endpoint
        return register

    def get(self, path: str, **route_kwargs: Any) -> Callable[[Endpoint], Endpoint]:
        return self._declare("GET", path, route_kwargs)

    def post(self, path: str, **route_kwargs: Any) -> Callable[[Endpoint], Endpoint]:
        return self._declare("POST", path, route_kwargs)

    def put(self, path: str, **route_kwargs: Any) -> Callable[[Endpoint], Endpoint]:
        return self._declare("PUT", path, route_kwargs)

    def patch(self, path: str, **route_kwargs: Any) -> Callable[[Endpoint], Endpoint]:
        return self._declare("PATCH", path, route_kwargs)

    def delete(self, path: str, **route_kwargs: Any) -> Callable[[Endpoint], Endpoint]:
        return self._declare("DELETE", path, route_kwargs)

    def install(self, app: FastAPI) -> None:
        for method, path, endpoint, route_kwargs in self.table:
            kwargs = dict(route_kwargs)         # a table is installed on every app built; never consumed by one
            dependencies = [*self.dependencies, *kwargs.pop("dependencies", ())]
            app.add_api_route(path, endpoint, methods=[method], dependencies=dependencies or None, **kwargs)
