"""Scalar reference equations, intentionally independent of tensor kernels."""
from fractions import Fraction
import math


def finite(value):
    if isinstance(value, bool) or value is None:
        raise ValueError('Expected a finite scalar')
    x = float(Fraction(str(value)))
    if not math.isfinite(x):
        raise ValueError('Expected a finite scalar')
    return x


def population(intervals, *, n0, horizon, eta=.5, q=0):
    n0, horizon = finite(n0), finite(horizon)
    if n0 <= 0 or horizon <= 0:
        raise ValueError('Positive population and horizon required')
    total = {'Human': 0., 'Zombie': 0.}
    previous = 0.
    for row in intervals:
        start, end = finite(row['start']), finite(row['end'])
        if start != previous or end < start or end > horizon:
            raise ValueError('Intervals must be contiguous and ordered')
        h,z=finite(row['Human']),finite(row['Zombie'])
        if min(h,z)<0 or h+z>n0:
            raise ValueError('Population conservation violated')
        total['Human'] += (end-start)*h/(n0*horizon)
        total['Zombie'] += (end-start)*z/(n0*horizon)
        previous=end
    if previous != horizon:
        raise ValueError('Incomplete population horizon')
    for f in total:
        total[f] += finite(eta)*finite(intervals[-1].get('terminal_'+f, intervals[-1][f]))/n0
    return {'cohort': total, 'competition': {'Human': total['Human']-finite(q)*total['Zombie'],
                                           'Zombie': total['Zombie']-finite(q)*total['Human']}}


def interval_reward(rate, elapsed, beta=0., events=()):
    rate,elapsed,beta=map(finite,(rate,elapsed,beta))
    if elapsed<0 or beta<0:
        raise ValueError('Invalid time or discount')
    value=rate*elapsed if beta==0 else rate*(-math.expm1(-beta*elapsed))/beta
    ids=set()
    for event in events:
        if event['id'] in ids: raise ValueError('Duplicate event')
        ids.add(event['id']);offset=finite(event['offset'])
        if not 0<=offset<=elapsed: raise ValueError('Event outside interval')
        value += math.exp(-beta*offset)*finite(event['value'])
    return value


def gae(rewards, values, durations, *, beta=0., tau=120., terminal=True, bootstrap=0.):
    if not (len(rewards)==len(values)==len(durations)) or not rewards:
        raise ValueError('Nonempty matching vectors required')
    beta,tau=finite(beta),finite(tau)
    if beta<0 or tau<=0: raise ValueError('Invalid discount/trace timescale')
    advantages=[0.]*len(rewards);residuals=[0.]*len(rewards)
    continuation=0.
    for i in reversed(range(len(rewards))):
        dt=finite(durations[i])
        if dt<=0: raise ValueError('Physical decision interval must be positive')
        next_value=(0. if terminal else finite(bootstrap)) if i==len(rewards)-1 else finite(values[i+1])
        delta=finite(rewards[i])+math.exp(-beta*dt)*next_value-finite(values[i])
        continuation=delta+math.exp(-beta*dt-dt/tau)*continuation
        residuals[i]=delta;advantages[i]=continuation
    return {'residuals':residuals,'advantages':advantages,
            'targets':[a+finite(v) for a,v in zip(advantages,values)]}


def categorical(logits,mask):
    if len(logits)!=len(mask) or not any(mask): raise ValueError('No valid actions')
    valid=[finite(x) for x,m in zip(logits,mask) if m]
    offset=max(valid);weights=[math.exp(finite(x)-offset) if m else 0. for x,m in zip(logits,mask)]
    total=sum(weights);probabilities=[x/total for x in weights]
    return {'probabilities':probabilities,'entropy':-sum(p*math.log(p) for p in probabilities if p)}


def surrogate(ratio,advantage,clip=.2):
    r,a,c=map(finite,(ratio,advantage,clip))
    if r<0 or not 0<c<1: raise ValueError('Invalid PPO ratio/clip')
    return min(r*a,min(max(r,1-c),1+c)*a)


def kl(old,new):
    if len(old)!=len(new) or not old: raise ValueError('Shape mismatch')
    if any(finite(x)<0 for x in old+new): raise ValueError('Negative probability')
    if not math.isclose(sum(old),1,abs_tol=1e-12) or not math.isclose(sum(new),1,abs_tol=1e-12):
        raise ValueError('Unnormalized distribution')
    return sum(p*math.log(p/q) for p,q in zip(old,new) if p)


def combined_advantages(individual,team,alpha=.25):
    if len(individual)!=len(team) or not team: raise ValueError('Shape mismatch')
    mixed=[finite(alpha)*finite(i)+(1-finite(alpha))*finite(t) for i,t in zip(individual,team)]
    mean=sum(mixed)/len(mixed);sd=math.sqrt(sum((x-mean)**2 for x in mixed)/len(mixed))
    return {'mixed':mixed,'normalized':[(x-mean)/(sd+1e-8) for x in mixed]}


def quantile(values,p):
    if not values or not 0<=p<=1: raise ValueError('Invalid quantile')
    xs=sorted(finite(x) for x in values);pos=(len(xs)-1)*p;lo=int(pos);hi=min(lo+1,len(xs)-1)
    return xs[lo]+(xs[hi]-xs[lo])*(pos-lo)


def capability(delta,low,survival_decline):
    return {'practical':finite(delta)>=.05,'confidence':finite(low)>0,
            'survival_guard':finite(survival_decline)<=.05,
            'qualified':finite(delta)>=.05 and finite(low)>0 and finite(survival_decline)<=.05}
