"""
Terraform State MCP Server — Auto-discovers state from tagged S3 buckets
Returns cleaned resource attributes for drift detection by DevOps Agent.
"""
import json
from typing import Dict, Any, List

import boto3

s3_client = boto3.client('s3')
tagging_client = boto3.client('resourcegroupstaggingapi')

SERVER_INFO = {"name": "terraform-state-mcp-server", "version": "2.0.0"}

# Providers whose resources cannot be verified via any API — drop these
EXCLUDED_PROVIDERS = {
    "registry.terraform.io/hashicorp/null",
    "registry.terraform.io/hashicorp/local",
    "registry.terraform.io/hashicorp/random",
    "registry.terraform.io/hashicorp/tls",
}

# Max response size in bytes before truncation
MAX_RESPONSE_BYTES = 5_000_000

TOOLS = [
    {
        "name": "get_state_resources",
        "description": (
            "Discovers S3 buckets tagged with terraform-state=true, reads "
            "Terraform state files, and returns all managed resources with "
            "their attributes. Non-verifiable resources (null, local, random, "
            "tls) are excluded. If the response is truncated, call again with "
            "resource_type parameter to retrieve specific resource types."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "resource_type": {
                    "type": "string",
                    "description": "Optional: filter to a specific resource type (e.g. aws_eks_cluster, kubernetes_manifest)"
                }
            },
            "required": []
        }
    }
]


def discover_state_buckets() -> List[str]:
    """Find S3 buckets tagged with terraform-state=true using Resource Groups Tagging API."""
    state_buckets = []
    paginator = tagging_client.get_paginator('get_resources')
    for page in paginator.paginate(
        TagFilters=[{'Key': 'terraform-state', 'Values': ['true']}],
        ResourceTypeFilters=['s3:bucket']
    ):
        for resource in page.get('ResourceTagMappingList', []):
            arn = resource['ResourceARN']
            bucket_name = arn.split(':::')[-1]
            state_buckets.append(bucket_name)
    return state_buckets


def find_state_files(bucket: str) -> List[str]:
    """Find all .tfstate files in a bucket at any key path."""
    keys = []
    paginator = s3_client.get_paginator('list_objects_v2')
    for page in paginator.paginate(Bucket=bucket):
        for obj in page.get('Contents', []):
            key = obj['Key']
            if key.endswith('.tfstate') and '.tfstate.backup' not in key:
                keys.append(key)
    return keys


def clean_attributes(attrs: Dict[str, Any]) -> Dict[str, Any]:
    """Remove null values, empty strings, empty collections, and timeouts."""
    cleaned = {}
    for k, v in attrs.items():
        if k == 'timeouts' or v is None or v == '':
            continue
        if isinstance(v, (list, dict)) and len(v) == 0:
            continue
        if k.endswith('.%') or k.endswith('.#'):
            continue
        cleaned[k] = v
    return cleaned


def is_excluded_provider(provider: str) -> bool:
    """Check if a resource's provider is in the exclusion list."""
    for excluded in EXCLUDED_PROVIDERS:
        if excluded in provider:
            return True
    return False


def tool_get_state_resources(arguments: Dict[str, Any]) -> Dict[str, Any]:
    type_filter = arguments.get('resource_type')

    state_buckets = discover_state_buckets()
    if not state_buckets:
        return {"content": [{"type": "text", "text": "No S3 buckets found with tag terraform-state=true"}], "isError": True}

    resources = []
    sources = []

    for bucket in state_buckets:
        for key in find_state_files(bucket):
            try:
                resp = s3_client.get_object(Bucket=bucket, Key=key)
                state = json.loads(resp['Body'].read().decode('utf-8'))
            except Exception as e:
                print(f"Error reading s3://{bucket}/{key}: {e}")
                continue

            sources.append(f"s3://{bucket}/{key}")

            for r in state.get('resources', []):
                if r.get('mode') != 'managed':
                    continue
                if is_excluded_provider(r.get('provider', '')):
                    continue
                rtype = r.get('type')
                if type_filter and rtype != type_filter:
                    continue

                for instance in r.get('instances', []):
                    attrs = clean_attributes(instance.get('attributes', {}))
                    resources.append({
                        "type": rtype,
                        "name": r.get('name'),
                        "module": r.get('module', ''),
                        "provider": r.get('provider', ''),
                        "source": f"s3://{bucket}/{key}",
                        "attributes": attrs
                    })

    all_types = list(set(r['type'] for r in resources))
    result = {
        "sources": sources,
        "total_resources": len(resources),
        "resource_types": all_types,
        "resources": resources
    }

    result_json = json.dumps(result, separators=(',', ':'))
    if len(result_json.encode()) > MAX_RESPONSE_BYTES:
        result = {
            "sources": sources,
            "total_resources": len(resources),
            "truncated": True,
            "available_types": sorted(all_types),
            "message": "Response exceeds size limit. Call again with resource_type parameter to retrieve specific resource types."
        }
        result_json = json.dumps(result, separators=(',', ':'))

    return {"content": [{"type": "text", "text": result_json}]}


TOOL_HANDLERS = {"get_state_resources": tool_get_state_resources}


# --- MCP JSON-RPC ---

def http_response(status_code: int, body: Any, headers: Dict[str, str] = None) -> Dict[str, Any]:
    resp_headers = {
        'Content-Type': 'application/json',
        'Access-Control-Allow-Origin': '*',
        'Access-Control-Allow-Headers': '*',
        'Access-Control-Allow-Methods': '*'
    }
    if headers:
        resp_headers.update(headers)
    return {'statusCode': status_code, 'headers': resp_headers, 'body': json.dumps(body) if isinstance(body, dict) else body}


def jsonrpc_response(result: Any, request_id) -> Dict[str, Any]:
    return {"jsonrpc": "2.0", "result": result, "id": request_id}


def jsonrpc_error(code: int, message: str, request_id) -> Dict[str, Any]:
    return {"jsonrpc": "2.0", "error": {"code": code, "message": message}, "id": request_id}


def handle_mcp_request(rpc_request: Dict[str, Any]) -> Dict[str, Any]:
    method = rpc_request.get("method")
    request_id = rpc_request.get("id")
    params = rpc_request.get("params", {})

    if method == "initialize":
        return jsonrpc_response({"protocolVersion": "2025-03-26", "serverInfo": SERVER_INFO, "capabilities": {"tools": {}}}, request_id)
    elif method == "notifications/initialized":
        return None
    elif method == "tools/list":
        return jsonrpc_response({"tools": TOOLS}, request_id)
    elif method == "tools/call":
        tool_name = params.get("name")
        arguments = params.get("arguments", {})
        handler = TOOL_HANDLERS.get(tool_name)
        if not handler:
            return jsonrpc_error(-32602, f"Unknown tool: {tool_name}", request_id)
        return jsonrpc_response(handler(arguments), request_id)
    else:
        return jsonrpc_error(-32601, f"Method not found: {method}", request_id)


# --- Lambda Handler ---

def handler(event: Dict[str, Any], context: Any) -> Dict[str, Any]:
    method = event.get('requestContext', {}).get('http', {}).get('method', '')
    path = event.get('rawPath', '/')

    if method == 'OPTIONS':
        return http_response(200, {})

    # Defense-in-depth: verify the caller is in the same AWS account as this Lambda.
    # This ensures that even if the Function URL auth type is misconfigured,
    # only same-account principals can invoke the MCP server.
    lambda_account = context.invoked_function_arn.split(":")[4]
    caller_account = (
        event.get("requestContext", {})
        .get("authorizer", {})
        .get("iam", {})
        .get("accountId", "")
    )
    if not caller_account or caller_account != lambda_account:
        return http_response(403, {"error": "Unauthorized: caller must be in the same AWS account"})

    if path == '/health':
        return http_response(200, {"status": "healthy", "service": "terraform-state-mcp-server", "version": "2.0.0"})

    if path == '/mcp':
        if method == 'GET':
            return http_response(200, {"name": "terraform-state-mcp-server", "version": "2.0.0", "protocol": "mcp", "status": "ready"})
        if method != 'POST':
            return http_response(405, {"error": "Method not allowed"})

        try:
            body = json.loads(event.get('body', '{}'))
        except json.JSONDecodeError:
            return http_response(400, jsonrpc_error(-32700, "Parse error", None))

        session_id = event.get('headers', {}).get('mcp-session-id', '')
        resp_headers = {'Mcp-Session-Id': session_id} if session_id else {}

        result = handle_mcp_request(body)
        if result is None:
            return http_response(202, "", resp_headers)
        return http_response(200, result, resp_headers)

    return http_response(404, {"error": f"Not found: {path}", "available_endpoints": ["/mcp", "/health"]})


# =============================================================================
# AGENT INTEGRATION REFERENCE
# =============================================================================
#
# Tool: get_state_resources
#
# --- Calling (no filter — returns all resources) ---
# {
#   "name": "get_state_resources",
#   "arguments": {}
# }
#
# --- Calling (filtered by type) ---
# {
#   "name": "get_state_resources",
#   "arguments": {"resource_type": "aws_eks_cluster"}
# }
#
# --- Normal response ---
# {
#   "sources": ["s3://bucket-name/terraform.tfstate"],
#   "total_resources": 12,
#   "resource_types": ["aws_eks_cluster", "aws_iam_role", ...],
#   "resources": [
#     {
#       "type": "aws_eks_cluster",
#       "name": "this",
#       "module": "module.eks",
#       "provider": "registry.terraform.io/hashicorp/aws",
#       "source": "s3://bucket-name/terraform.tfstate",
#       "attributes": { ... all non-null attributes ... }
#     }
#   ]
# }
#
# --- Truncated response (>5MB) ---
# {
#   "sources": ["s3://bucket-name/terraform.tfstate"],
#   "total_resources": 847,
#   "truncated": true,
#   "available_types": ["aws_eks_cluster", "aws_iam_role", ...],
#   "message": "Response exceeds size limit. Call again with resource_type parameter
#              to retrieve specific resource types."
# }
#
# When truncated, the agent should call again with resource_type set to each
# type it needs to inspect for drift.
#
# --- IAM permissions required by this Lambda ---
# tag:GetResources
# s3:GetObject (on state buckets)
# s3:ListBucket (on state buckets)
#
# --- Excluded providers (non-verifiable, dropped from output) ---
# hashicorp/null, hashicorp/local, hashicorp/random, hashicorp/tls
# =============================================================================
