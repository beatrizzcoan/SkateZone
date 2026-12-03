import json
import platform
import subprocess
from pathlib import Path

import pulumi
import pulumi_aws as aws

stack = pulumi.get_stack()
is_prod = stack == "prod"
config = pulumi.Config()
domain = config.get("domain")
google_client_id = "465644956863-hsvb00mn0j2d98bg0r1ma0d0v5b1fmlr.apps.googleusercontent.com"

if is_prod and domain:
    zone = aws.route53.Zone("skatezone-zone", name=domain)

# --- DynamoDB Tables (SkateZone) ---
tracks_table = aws.dynamodb.Table(
    "skatezone-tracks",
    attributes=[aws.dynamodb.TableAttributeArgs(name="id", type="S")],
    hash_key="id",
    billing_mode="PAY_PER_REQUEST",
)

events_table = aws.dynamodb.Table(
    "skatezone-events",
    attributes=[aws.dynamodb.TableAttributeArgs(name="id", type="S")],
    hash_key="id",
    billing_mode="PAY_PER_REQUEST",
)

users_table = aws.dynamodb.Table(
    "skatezone-users",
    attributes=[aws.dynamodb.TableAttributeArgs(name="id", type="S")],
    hash_key="id",
    billing_mode="PAY_PER_REQUEST",
)

notifications_table = aws.dynamodb.Table(
    "skatezone-notifications",
    attributes=[aws.dynamodb.TableAttributeArgs(name="id", type="S")],
    hash_key="id",
    billing_mode="PAY_PER_REQUEST",
)

# --- IAM Role & Policies ---
lambda_role = aws.iam.Role(
    "skatezone-lambda-role",
    assume_role_policy=json.dumps(
        {
            "Version": "2012-10-17",
            "Statement": [
                {
                    "Effect": "Allow",
                    "Principal": {"Service": "lambda.amazonaws.com"},
                    "Action": "sts:AssumeRole",
                }
            ],
        }
    ),
)

aws.iam.RolePolicyAttachment(
    "skatezone-lambda-logs",
    role=lambda_role.name,
    policy_arn="arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole",
)

aws.iam.RolePolicy(
    "skatezone-dynamodb-policy",
    role=lambda_role.id,
    policy=pulumi.Output.all(
        tracks_table.arn, events_table.arn, users_table.arn, notifications_table.arn
    ).apply(
        lambda arns: json.dumps(
            {
                "Version": "2012-10-17",
                "Statement": [
                    {
                        "Effect": "Allow",
                        "Action": [
                            "dynamodb:GetItem",
                            "dynamodb:PutItem",
                            "dynamodb:UpdateItem",
                            "dynamodb:DeleteItem",
                            "dynamodb:Scan",
                            "dynamodb:Query",
                            "dynamodb:BatchWriteItem",
                        ],
                        "Resource": arns,
                    }
                ],
            }
        )
    ),
)

api = aws.apigatewayv2.Api("skatezone-api", protocol_type="HTTP")

aws.apigatewayv2.Stage(
    "skatezone-api-stage",
    api_id=api.id,
    name="$default",
    auto_deploy=True,
)


def create_route_function(
    resource_name,
    method,
    path,
    code_path,
    env_vars,
    runtime=aws.lambda_.Runtime.PYTHON3D11,
    handler="app.lambda_handler",
):
    fn = aws.lambda_.Function(
        resource_name,
        role=lambda_role.arn,
        runtime=runtime,
        handler=handler,
        timeout=15,
        code=pulumi.FileArchive(code_path),
        environment=aws.lambda_.FunctionEnvironmentArgs(variables=env_vars),
    )

    integration = aws.apigatewayv2.Integration(
        f"{resource_name}-integration",
        api_id=api.id,
        integration_type="AWS_PROXY",
        integration_method="POST",
        integration_uri=fn.invoke_arn,
        payload_format_version="2.0",
    )

    aws.apigatewayv2.Route(
        f"{resource_name}-route",
        api_id=api.id,
        route_key=f"{method} {path}",
        target=integration.id.apply(lambda i: f"integrations/{i}"),
    )

    aws.lambda_.Permission(
        f"{resource_name}-apigw-permission",
        function=fn.name,
        action="lambda:InvokeFunction",
        principal="apigateway.amazonaws.com",
        source_arn=api.execution_arn.apply(lambda a: f"{a}/*/*"),
    )

    return fn


# --- Mapeamento das Funções Lambda (aws-sam) ---

# 1. Pistas (Tracks)
get_tracks_fn = create_route_function(
    "skatezone-get-tracks", "GET", "/tracks", "../aws-sam/get_tracks", {"TABLE_NAME": tracks_table.name}
)
get_nearby_tracks_fn = create_route_function(
    "skatezone-get-nearby-tracks", "GET", "/tracks/nearby", "../aws-sam/get_nearby_tracks", {"TABLE_NAME": tracks_table.name}
)
get_track_details_fn = create_route_function(
    "skatezone-get-track-details", "GET", "/tracks/details", "../aws-sam/get_track_details", {"TABLE_NAME": tracks_table.name}
)
post_track_fn = create_route_function(
    "skatezone-post-track", "POST", "/tracks", "../aws-sam/post_track", {"TABLE_NAME": tracks_table.name}
)
delete_track_fn = create_route_function(
    "skatezone-delete-track", "DELETE", "/tracks", "../aws-sam/delete_track", {"TABLE_NAME": tracks_table.name}
)
post_track_photo_fn = create_route_function(
    "skatezone-post-track-photo", "POST", "/tracks/photo", "../aws-sam/post_track_photo", {"TABLE_NAME": tracks_table.name}
)
post_track_rating_fn = create_route_function(
    "skatezone-post-track-rating", "POST", "/tracks/rating", "../aws-sam/post_track_rating", {"TABLE_NAME": tracks_table.name}
)

# 2. Eventos (Events)
get_events_fn = create_route_function(
    "skatezone-get-events", "GET", "/events", "../aws-sam/get_events", {"TABLE_NAME": events_table.name}
)
post_event_fn = create_route_function(
    "skatezone-post-event", "POST", "/events", "../aws-sam/post_event", {"TABLE_NAME": events_table.name}
)
put_event_fn = create_route_function(
    "skatezone-put-event", "PUT", "/events", "../aws-sam/put_event", {"TABLE_NAME": events_table.name}
)
delete_event_fn = create_route_function(
    "skatezone-delete-event", "DELETE", "/events", "../aws-sam/delete_event", {"TABLE_NAME": events_table.name}
)
post_event_interest_fn = create_route_function(
    "skatezone-post-event-interest", "POST", "/events/interest", "../aws-sam/post_event_interest", {"TABLE_NAME": events_table.name}
)

# 3. Autenticação e Usuários (Users / Profile)
login_fn = create_route_function(
    "skatezone-login",
    "POST",
    "/login",
    "../aws-sam/login",
    {
        "TABLE_NAME": users_table.name,
        "GOOGLE_CLIENT_ID": google_client_id,
        "JWT_SECRET": config.require_secret("jwtSecret"),
    },
)
get_profile_fn = create_route_function(
    "skatezone-get-profile", "GET", "/profile", "../aws-sam/get_profile", {"TABLE_NAME": users_table.name}
)
post_profile_fn = create_route_function(
    "skatezone-post-profile", "POST", "/profile", "../aws-sam/post_profile", {"TABLE_NAME": users_table.name}
)
get_user_history_fn = create_route_function(
    "skatezone-get-user-history", "GET", "/user/history", "../aws-sam/get_user_history", {"TABLE_NAME": users_table.name}
)

# 4. Moderação e Notificações (Admin / Notifications)
get_admin_moderation_fn = create_route_function(
    "skatezone-get-admin-moderation", "GET", "/admin/moderation", "../aws-sam/get_admin_moderation", {"TABLE_NAME": tracks_table.name}
)
post_admin_moderation_fn = create_route_function(
    "skatezone-post-admin-moderation", "POST", "/admin/moderation", "../aws-sam/post_admin_moderation", {"TABLE_NAME": tracks_table.name}
)
send_notifications_fn = aws.lambda_.Function(
    "skatezone-send-notifications",
    role=lambda_role.arn,
    runtime=aws.lambda_.Runtime.PYTHON3D11,
    handler="app.lambda_handler",
    timeout=120,
    code=pulumi.FileArchive("../aws-sam/send_notifications"),
    environment=aws.lambda_.FunctionEnvironmentArgs(
        variables={
            "EVENTS_TABLE": events_table.name,
            "USERS_TABLE": users_table.name,
            "NOTIFICATIONS_TABLE": notifications_table.name,
            "SMTP_USER": config.require("smtpUser"),
            "SMTP_PASSWORD": config.require_secret("smtpPassword"),
            "REMINDER_DAYS_BEFORE": "7,1",
        }
    ),
)

notifications_rule = aws.cloudwatch.EventRule(
    "skatezone-notifications-schedule",
    schedule_expression="cron(0 12 * * ? *)",  # 09:00 em Brasília (UTC-3)
)
aws.cloudwatch.EventTarget(
    "skatezone-notifications-target",
    rule=notifications_rule.name,
    arn=send_notifications_fn.arn,
)
aws.lambda_.Permission(
    "skatezone-notifications-permission",
    function=send_notifications_fn.name,
    action="lambda:InvokeFunction",
    principal="events.amazonaws.com",
    source_arn=notifications_rule.arn,
)

web_bucket = aws.s3.Bucket(
    "skatezone-web-bucket",
    tags={"Name": "skatezone-web"},
    acl="private",
)

oai = aws.cloudfront.OriginAccessIdentity(
    "skatezone-oai",
    comment="OAI for skatezone-web S3 bucket",
)

aws.s3.BucketPolicy(
    "skatezone-web-bucket-policy",
    bucket=web_bucket.id,
    policy=pulumi.Output.concat(
        '{"Version":"2012-10-17","Statement":[{"Effect":"Allow","Principal":{"AWS":"',
        oai.iam_arn,
        '"},"Action":"s3:GetObject","Resource":"',
        web_bucket.arn,
        '/*"}]}',
    ),
)

web_dir = Path(__file__).parent / "web-react"
dist_dir = web_dir / "dist"
content_types = {
    ".html": "text/html",
    ".js": "application/javascript",
    ".css": "text/css",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".json": "application/json",
}

if (web_dir / "package.json").exists():
    shell_cmd = platform.system() == "Windows"
    npm_cmd = "npm.cmd" if platform.system() == "Windows" else "npm"
    install_subcommand = "ci" if (web_dir / "package-lock.json").exists() else "install"

    subprocess.run([npm_cmd, install_subcommand], cwd=web_dir, check=True, shell=shell_cmd)
    subprocess.run([npm_cmd, "run", "build"], cwd=web_dir, check=True, shell=shell_cmd)

    if dist_dir.exists():
        for file_path in dist_dir.rglob("*"):
            if file_path.is_file():
                relative_path = file_path.relative_to(dist_dir)
                mime_type = content_types.get(file_path.suffix.lower(), "application/octet-stream")
                aws.s3.BucketObject(
                    f"web-{relative_path.as_posix().replace('/', '-').replace('.', '_')}",
                    bucket=web_bucket.id,
                    key=relative_path.as_posix(),
                    source=pulumi.FileAsset(str(file_path)),
                    content_type=mime_type,
                    cache_control=(
                        "max-age=0, no-cache"
                        if relative_path.name == "index.html"
                        else "max-age=3600"
                    ),
                )

aliases = []
viewer_cert = aws.cloudfront.DistributionViewerCertificateArgs(
    cloudfront_default_certificate=True,
)

if is_prod and domain:
    us_east_1 = aws.Provider("us-east-1", region="us-east-1")
    cert = aws.acm.Certificate(
        "skatezone-cert",
        domain_name=domain,
        validation_method="DNS",
        opts=pulumi.ResourceOptions(provider=us_east_1),
    )
    validation_record = aws.route53.Record(
        "skatezone-cert-validation",
        name=cert.domain_validation_options[0].resource_record_name,
        zone_id=zone.zone_id,
        type=cert.domain_validation_options[0].resource_record_type,
        records=[cert.domain_validation_options[0].resource_record_value],
        ttl=60,
    )
    cert_validation = aws.acm.CertificateValidation(
        "skatezone-cert-val",
        certificate_arn=cert.arn,
        validation_record_fqdns=[validation_record.fqdn],
        opts=pulumi.ResourceOptions(provider=us_east_1),
    )
    aliases = [domain]
    viewer_cert = aws.cloudfront.DistributionViewerCertificateArgs(
        acm_certificate_arn=cert_validation.certificate_arn,
        ssl_support_method="sni-only",
        minimum_protocol_version="TLSv1.2_2021",
    )

api_hostname = api.api_endpoint.apply(lambda e: e.replace("https://", "").split("/")[0])
s3_domain = web_bucket.bucket_regional_domain_name


def create_api_cache_behavior(path_pattern):
    return aws.cloudfront.DistributionOrderedCacheBehaviorArgs(
        path_pattern=path_pattern,
        target_origin_id="api",
        viewer_protocol_policy="redirect-to-https",
        allowed_methods=["GET", "HEAD", "OPTIONS", "PUT", "POST", "PATCH", "DELETE"],
        cached_methods=["GET", "HEAD"],
        min_ttl=0,
        default_ttl=0,
        max_ttl=0,
        forwarded_values=aws.cloudfront.DistributionOrderedCacheBehaviorForwardedValuesArgs(
            query_string=True,
            headers=[
                "Authorization",
                "Accept",
                "Content-Type",
                "Origin",
                "Access-Control-Request-Method",
                "Access-Control-Request-Headers",
            ],
            cookies=aws.cloudfront.DistributionOrderedCacheBehaviorForwardedValuesCookiesArgs(
                forward="all"
            ),
        ),
    )


api_patterns = [
    "/tracks*",
    "/events*",
    "/login*",
    "/profile*",
    "/user*",
    "/admin*",
]

distribution = aws.cloudfront.Distribution(
    "skatezone-cdn",
    enabled=True,
    is_ipv6_enabled=True,
    http_version="http2and3",
    aliases=aliases,
    default_root_object="index.html",
    origins=[
        aws.cloudfront.DistributionOriginArgs(
            domain_name=api_hostname,
            origin_id="api",
            custom_origin_config=aws.cloudfront.DistributionOriginCustomOriginConfigArgs(
                http_port=80,
                https_port=443,
                origin_protocol_policy="https-only",
                origin_ssl_protocols=["TLSv1.2"],
            ),
        ),
        aws.cloudfront.DistributionOriginArgs(
            domain_name=s3_domain,
            origin_id="s3",
            s3_origin_config=aws.cloudfront.DistributionOriginS3OriginConfigArgs(
                origin_access_identity=oai.cloudfront_access_identity_path,
            ),
        ),
    ],
    default_cache_behavior=aws.cloudfront.DistributionDefaultCacheBehaviorArgs(
        target_origin_id="s3",
        viewer_protocol_policy="redirect-to-https",
        allowed_methods=["GET", "HEAD"],
        cached_methods=["GET", "HEAD"],
        forwarded_values=aws.cloudfront.DistributionDefaultCacheBehaviorForwardedValuesArgs(
            query_string=False,
            cookies=aws.cloudfront.DistributionDefaultCacheBehaviorForwardedValuesCookiesArgs(
                forward="none"
            ),
        ),
    ),
    ordered_cache_behaviors=[create_api_cache_behavior(p) for p in api_patterns],
    viewer_certificate=viewer_cert,
    restrictions=aws.cloudfront.DistributionRestrictionsArgs(
        geo_restriction=aws.cloudfront.DistributionRestrictionsGeoRestrictionArgs(
            restriction_type="none"
        )
    ),
)

if is_prod and domain:
    for rtype in ["A", "AAAA"]:
        aws.route53.Record(
            f"skatezone-alias-{rtype}",
            zone_id=zone.zone_id,
            name=domain,
            type=rtype,
            aliases=[
                aws.route53.RecordAliasArgs(
                    name=distribution.domain_name,
                    zone_id=distribution.hosted_zone_id,
                    evaluate_target_health=False,
                )
            ],
        )

pulumi.export("tracks_table_name", tracks_table.name)
pulumi.export("events_table_name", events_table.name)
pulumi.export("users_table_name", users_table.name)
pulumi.export("notifications_table_name", notifications_table.name)
pulumi.export("api_url", api.api_endpoint)
pulumi.export("s3_bucket", web_bucket.id)
pulumi.export(
    "url",
    (
        f"https://{domain}"
        if (is_prod and domain)
        else distribution.domain_name.apply(lambda d: f"https://{d}")
    ),
)