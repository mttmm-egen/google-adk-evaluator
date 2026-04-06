"""
utils.py — shared helpers for capture.py and convert.py.
"""

_KEY_MAP = {
    "functionCall": "function_call",
    "functionResponse": "function_response",
    "thoughtSignature": "thought_signature",
    "invocationId": "invocation_id",
    "inlineData": "inline_data",
    "fileData": "file_data",
    "executableCode": "executable_code",
    "codeExecutionResult": "code_execution_result",
}


def convert_keys(obj, *, keep_thought_signature: bool = True):
    if isinstance(obj, dict):
        out = {}
        for k, v in obj.items():
            new_k = _KEY_MAP.get(k, k)
            if new_k == "thought_signature" and not keep_thought_signature:
                continue
            out[new_k] = convert_keys(v, keep_thought_signature=keep_thought_signature)
        return out
    if isinstance(obj, list):
        return [convert_keys(i, keep_thought_signature=keep_thought_signature) for i in obj]
    return obj


def build_user_state(user_id: str, user_email: str, user_name: str) -> dict:
    """Build user context state dict from user fields."""
    ctx_parts = []
    if user_id:
        ctx_parts.append(f"- User ID: {user_id}")
    if user_email:
        ctx_parts.append(f"- User Email: {user_email}")
    if user_name:
        ctx_parts.append(f"- User Name: {user_name}")

    user_context_instruction = (
        "Current User Context:\n" + "\n".join(ctx_parts)
        if ctx_parts
        else "No user context available."
    )

    state: dict = {}
    if user_id:
        state["user_id"] = user_id
    if user_email:
        state["user_email"] = user_email
    if user_name:
        state["user_name"] = user_name
    state["user_context_instruction"] = user_context_instruction
    return state
