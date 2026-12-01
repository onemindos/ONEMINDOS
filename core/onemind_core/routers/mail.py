# SPDX-License-Identifier: Apache-2.0
"""Mail API; processed messages are read from the D0 record routes."""

from fastapi import Depends, FastAPI, Request, Response

from ..apimodels import Action
from ..builtin_apps.mail.models import AccountRef, AccountSummary, MailPreview, MailRequest, MailSync
from ..builtin_apps.mail.service import Mail
from ..errors import ApiError, error_responses
from ..identity.scopes import register_route_scope
from .builtin_apps import IdempotencyKey

ORDER = 161
BASE = "/v1/mail"
SECURITY = {"security": [{"bearer": ["builtin-records:read"]}]}
REQUEST = {"security": [{"bearer": ["actions:request"]}]}
APPROVE = {"security": [{"bearer": ["actions:approve"]}]}
register_route_scope("GET,HEAD", BASE + "/accounts", ("builtin-records:read",))
register_route_scope("POST", BASE + "/(sync|requests)", ("actions:request",))
register_route_scope("GET,HEAD", BASE + "/requests/[^/]+", ("actions:approve",))


def register(app: FastAPI, gw):
    if "mail" not in app.state.builtin_apps.registry:
        return
    svc = Mail(app.state.builtin_apps, app.state.app_secrets)
    svc.register_actions()
    app.state.mail = svc
    principal = Depends(gw.principal)
    errors = error_responses(401, 403, 404, 409, 422, 503)

    def owner(request: Request, response: Response, p=principal):
        if not p.is_owner:
            raise ApiError(403, "permission_denied", "Mail belongs to the account owner")
        svc.builtin.entry("mail", request, p)
        response.headers["Cache-Control"] = "no-store"
        return p

    @app.get(BASE + "/accounts", operation_id="mail.accounts", tags=["mail"], openapi_extra=SECURITY,
             response_model=list[AccountSummary], responses=errors)
    def accounts(p=Depends(owner)):
        return svc.accounts(p.id)

    @app.post(BASE + "/sync", operation_id="mail.sync", tags=["mail"], openapi_extra=REQUEST,
              response_model=MailSync, responses=errors)
    def sync(body: AccountRef, idempotency_key: IdempotencyKey, p=Depends(owner)):
        return svc.sync(p, body.account_id)

    @app.post(BASE + "/requests", operation_id="mail.request", tags=["mail"], openapi_extra=REQUEST,
              response_model=Action, status_code=201, responses={200: {"model": Action}, **errors})
    def request_change(response: Response, body: MailRequest, idempotency_key: IdempotencyKey, p=Depends(owner)):
        action, created = svc.request(p, body, idempotency_key)
        if not created:
            response.status_code = 200
        return action

    @app.get(BASE + "/requests/{action_id}", operation_id="mail.preview", tags=["mail"], openapi_extra=APPROVE,
             response_model=MailPreview, responses=errors)
    def preview(action_id: str, p=Depends(owner)):
        return svc.preview(p, action_id)
