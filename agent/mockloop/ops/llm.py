"""One-shot structured LLM call for ops agents, routed by LLM_PROVIDER.

Returns (parsed, model_used) so ledger entries can cite the model that made
the decision.
"""

from pydantic import BaseModel

from mockloop import config


async def structured(
    system: str, prompt: str, schema: type[BaseModel]
) -> tuple[BaseModel, str]:
    if config.LLM_PROVIDER == "anthropic":
        return await _anthropic(system, prompt, schema)
    if config.LLM_PROVIDER == "google":
        return await _google(system, prompt, schema)
    return await _openai(system, prompt, schema)


async def _anthropic(system, prompt, schema):
    from anthropic import AsyncAnthropic

    response = await AsyncAnthropic().messages.parse(
        model=config.OPS_MODEL_ANTHROPIC,
        max_tokens=4096,
        system=system,
        messages=[{"role": "user", "content": prompt}],
        output_format=schema,
    )
    return response.parsed_output, config.OPS_MODEL_ANTHROPIC


async def _google(system, prompt, schema):
    from google import genai
    from google.genai import types

    client = genai.Client(api_key=config.GOOGLE_API_KEY)
    response = await client.aio.models.generate_content(
        model=config.OPS_MODEL_GOOGLE,
        contents=prompt,
        config=types.GenerateContentConfig(
            system_instruction=system,
            response_mime_type="application/json",
            response_schema=schema,
        ),
    )
    parsed = response.parsed
    if not isinstance(parsed, schema):
        raise RuntimeError("ops agent returned no parsed output (blocked?)")
    return parsed, config.OPS_MODEL_GOOGLE


async def _openai(system, prompt, schema):
    from openai import AsyncOpenAI

    response = await AsyncOpenAI().chat.completions.parse(
        model=config.OPS_MODEL_OPENAI,
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": prompt},
        ],
        response_format=schema,
    )
    parsed = response.choices[0].message.parsed
    if parsed is None:
        raise RuntimeError("ops agent returned no parsed output (refusal?)")
    return parsed, config.OPS_MODEL_OPENAI
