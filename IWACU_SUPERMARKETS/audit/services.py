from audit.models import AuditLog

def record_audit_event(
    *,
    actor,
    action,
    scope,
    target,
    supermarket=None,
    details=None,
    ip_address=None,
    user_agent=''
):
    authenticated_actor = (
        actor
        if actor is not None and actor.is_authenticated
        else None
    )
    return AuditLog.objects.create(
        actor=authenticated_actor,
        actor_email=getattr(actor, 'email', '') or '',
        action=action,
        scope=scope,
        target_type=target._meta.label,
        target_id=str(target.pk),
        supermarket=supermarket,
        details=details or {},
        ip_address=ip_address,
        user_agent=user_agent,
    )