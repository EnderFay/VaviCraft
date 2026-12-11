"""Provider counters, never estimates or invented zeroes."""
import inspect


def normalize_usage(data,provider):
    data=data if isinstance(data,dict) else {}
    counts=data.get('usage',{}) if provider=='gigachat' else data
    counts=counts if isinstance(counts,dict) else {}
    def number(value):
        return value if type(value) is int and value>=0 else None
    incoming=number(counts.get('prompt_tokens' if provider=='gigachat' else 'prompt_eval_count'))
    outgoing=number(counts.get('completion_tokens' if provider=='gigachat' else 'eval_count'))
    total=number(counts.get('total_tokens')) if provider=='gigachat' else None
    if total is None and incoming is not None and outgoing is not None:
        total=incoming+outgoing
    model=data.get('model')
    return {'input_tokens':incoming,'output_tokens':outgoing,'total_tokens':total,
            'state':'reported' if total is not None else 'unknown',
            'actual_model':model[:200] if isinstance(model,str) else None}


async def publish_usage(callback,data):
    if callback:
        result=callback(data)
        if inspect.isawaitable(result):
            await result
