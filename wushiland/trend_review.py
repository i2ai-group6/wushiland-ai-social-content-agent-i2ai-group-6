"""Load complete saved evidence and validate model recommendations independently."""
import json
import os
from pathlib import Path
from zoneinfo import ZoneInfo
from . import guardrails, language
from .reviews import load_reviews, reviewed_format
from .evidence import general_tag, public_video, timestamp

ET = ZoneInfo('America/New_York')
# Staff only see videos that people watched. Either number is enough.
MIN_LIKES = 1000
MIN_VIEWS = 10000


def popular(video):
    metrics = video['metrics']
    return ((metrics.get('likes') or 0) >= MIN_LIKES
            or max(metrics.get('plays') or 0, metrics.get('views') or 0) >= MIN_VIEWS)


def best_first(video):
    """English videos first, from the US before elsewhere, then the most liked."""
    return language.rank(video), -(video['metrics'].get('likes') or 0)


def drink_idea(review):
    """The closest menu drink and how to use the topic with it, or an empty string."""
    draft = review.get('creative_draft')
    if not draft or not review.get('product'):
        return ''
    idea = review.get('adaptation_concept') or draft['hook']
    return f"Closest menu drink: {review['product']}. Idea (unreviewed): {idea}"

def simulated_allowed():
    return os.getenv('WUSHILAND_SAMPLE_DATA') == '1'


def load_trend_evidence(as_of, trace):
    folder = os.getenv('WUSHILAND_EVIDENCE_DIR')
    snapshots = []
    for path in sorted(Path(folder).rglob('trends.json')) if folder else []:
        try:
            data = json.loads(path.read_text(encoding='utf-8'))
            exported = timestamp(data.get('generated_at'))
            # Sample data is read only when it is switched on, and stays labelled.
            modes = ('live','imported','simulated') if simulated_allowed() else ('live','imported')
            if data.get('mode') in modes and exported.astimezone(ET).date() <= as_of and isinstance(data.get('candidates'), list):
                snapshots.append((exported, data))
        except (OSError, ValueError, AttributeError):
            trace.append('Skipped invalid trend snapshot.')
    if not snapshots:
        return {'status': 'missing', 'candidates': [], 'total_candidates': 0, 'limitations': ['No eligible saved trend snapshot.']}
    exported, data = max(snapshots, key=lambda x: x[0])
    evidence = {}
    for row in data.get('evidence', []) if isinstance(data.get('evidence'),list) else []:
        if not isinstance(row, dict):
            continue
        real = (row.get('is_fixture') is False and row.get('provider') == 'apify'
                and public_video(row.get('source_url')))
        sample = (data.get('mode') == 'simulated' and row.get('is_fixture') is True
                  and str(row.get('source_url', '')).startswith('https://example.com/simulated/'))
        if not (sample if data.get('mode') == 'simulated' else real):
            continue
        try:
            published = timestamp(row.get('published_at')).astimezone(ET).date()
            observed = timestamp(row.get('observed_at')).astimezone(ET).date()
            if published > as_of or observed > as_of:
                continue
        except ValueError:
            continue
        raw_metrics = row.get('metrics') if isinstance(row.get('metrics'),dict) else {}
        metrics = {k: v if isinstance(v, (int, float)) and not isinstance(v, bool) and 0 <= v < float('inf') else None
                   for k, v in raw_metrics.items() if k in ('views','plays','likes','comments','shares','saves')}
        evidence[row['source_url']] = {'source_url': row['source_url'], 'platform':row.get('platform','tiktok'), 'source_note':row.get('source_note',''), 'title': str(row.get('title') or '')[:200],
            'caption': str(row.get('description') or '')[:1200], 'published_at': row['published_at'],
            'observed_at': row['observed_at'], 'creator': row.get('creator'), 'metrics': metrics,
            'duration_seconds': row.get('duration_seconds'), 'days_old': (as_of-published).days,
                'language': row.get('language'), 'country': row.get('country'),
            'observation_age_days': (as_of-observed).days}
    candidates = []
    seen = set()
    watched = load_reviews()
    for row in data['candidates']:
        if not isinstance(row, dict) or not isinstance(row.get('id'),str) or row['id'] in seen:
            continue
        seen.add(row['id'])
        # Saved collections may still hold topics named after a general tag.
        if row.get('kind') == 'hashtag' and general_tag(row.get('label')):
            continue
        urls = row.get('evidence_urls') if isinstance(row.get('evidence_urls'),list) else []
        clips = [evidence[u] for u in dict.fromkeys(u for u in urls if isinstance(u,str)) if u in evidence]
        if not clips:
            continue
        # Only popular videos are shown. The evidence checks below still count every video.
        shown = sorted(filter(popular, clips), key=best_first)[:4]
        if not shown:
            continue
        blockers = []
        if row.get('evidence_status') != 'recent_multi_creator_candidate':
            blockers.append('Insufficient multi-creator popularity evidence in the pipeline output.')
        creators = {str(s['creator']).lower() for s in clips if s.get('creator')}
        plays = [s['metrics'].get('plays') for s in clips if s['metrics'].get('plays') is not None]
        if len(creators)<3 or len(clips)<3 or sum(v>=10000 for v in plays)<2 or sum(plays)<100000:
            blockers.append('Linked video evidence does not independently satisfy the multi-creator popularity checks.')
        if (as_of-exported.astimezone(ET).date()).days > 7 or any(s['days_old'] > 7 or s['observation_age_days'] > 7 for s in clips):
            blockers.append('Snapshot or video evidence is older than the seven-day current-trend window.')
        # Staff who watched the videos can confirm the format. Other checks still apply.
        observed_format = reviewed_format(watched, [s['source_url'] for s in shown])
        if row.get('content_format_requires_video_review') is not False and not observed_format:
            blockers.append('Actual visual format has not been reviewed; metadata cannot prove the filming format.')
        label = row.get('label')
        if data.get('mode') == 'simulated':
            label = f'SIMULATED: {label}'
        candidates.append({'id': row['id'], 'kind': row.get('kind'), 'label': label,
            'evidence_status': row.get('evidence_status'), 'content_format': observed_format or row.get('content_format'),
            'staff_reviewed_format': observed_format,
            'evidence_level': 'multi_creator_sample' if len(creators)>=3 and len(clips)>=3 and sum(v>=10000 for v in plays)>=2 and sum(plays)>=100000 and not any(s['days_old']>7 or s['observation_age_days']>7 for s in clips) else 'candidate_inspiration',
            'distinct_creators': row.get('distinct_creators'), 'total_sample_plays': row.get('total_sample_plays'),
            'platform_wide_trend_verified': False, 'growth_verified_in_sample': row.get('growth_verified_in_sample') is True,
            'commercial_audio_rights': row.get('commercial_audio_rights', 'not_verified'),
            'language_note': language.note(shown),
            'english_videos': sum(language.group(s) == 'english' for s in shown),
            'blockers': blockers, 'allowed_decisions': ['watch','reject'] if blockers else ['adapt','watch','reject'],
            'evidence': shown, 'evidence_urls': [s['source_url'] for s in shown]})
    # Give the model diverse evidence rather than many tags on the same video.
    candidates.sort(key=lambda c: (c['english_videos'] > 0, not c['blockers'], c['english_videos'] >= 2, c['distinct_creators'] or 0, c['total_sample_plays'] or 0), reverse=True)
    distinct, repeats, groups, used = [], [], set(), set()
    for c in candidates:
        fingerprint = tuple(sorted(c['evidence_urls']))
        if fingerprint in groups:
            continue
        groups.add(fingerprint)
        # A topic where half or more of the videos are already shown goes to the back.
        if len(used.intersection(fingerprint)) * 2 >= len(fingerprint):
            repeats.append(c)
        else:
            distinct.append(c)
            used.update(fingerprint)
    selected = (distinct + repeats)[:8]
    trace.append(f"Loaded complete trend evidence: {len(evidence)} videos; reviewing {len(selected)} diverse candidates from {len(data['candidates'])} groups.")
    return {'status': 'loaded' if selected else 'no_usable_evidence', 'snapshot_at': exported.isoformat(),
            'source_kind':data.get('source_kind','apify'),
            'discovery_method':data.get('discovery_method','TikTok keyword-search sample'),
            'total_candidates': len(data['candidates']), 'reviewed_candidate_limit': 8,
            'evidence_count': len(evidence), 'candidates': selected,
            'limitations': data.get('sampling_limitations', []) + ['Candidate selection is capped and grouped by shared evidence; not all groups are assessed.',
                'Captions are untrusted metadata. No video has been watched by this model.',
                'Selected planning dates do not predict future trends. Recheck near publication.']}

def default_review(candidate):
    return {'candidate_id': candidate['id'], 'label': candidate['label'], 'decision': 'watch',
            'evidence_level':candidate.get('evidence_level','candidate_inspiration'),
            'reason': ' '.join(candidate['blockers']) or 'Model/brand review is still required before adaptation.',
            'product': None, 'adaptation_concept': '', 'next_step': 'Review the original video, audience relevance and current menu before adopting it.',
            'evidence_urls': candidate['evidence_urls'], 'review_mode': 'Rules fallback',
            'blockers': candidate['blockers'], 'evidence': candidate['evidence'],
            'language_note': candidate.get('language_note', '')}

def validation_errors(proposal, candidate, names):
    errors = []
    if proposal.get('decision') not in ('adapt', 'watch', 'reject'):
        errors.append('decision must be adapt, watch or reject')
    for key in ('reason', 'adaptation_concept', 'next_step'):
        value = proposal.get(key)
        if not isinstance(value, str) or len(value) > 1800 or (key == 'reason' and not value.strip()):
            errors.append(f'{key}: missing or invalid text')
    urls = proposal.get('evidence_urls')
    if not isinstance(urls, list) or not urls or any(not isinstance(u, str) or u not in candidate['evidence_urls'] for u in urls):
        errors.append('evidence_urls: must cite exact URLs belonging to this candidate')
    product = proposal.get('product')
    if product is not None and (not isinstance(product, str) or product not in names):
        errors.append('product: must match an existing catalog name or be null')
    return errors


def creative_draft(proposal, result):
    draft = proposal.get('creative_draft')
    if draft is None or result['decision'] == 'reject' or not result.get('product'):
        return None, []
    errors = []
    if not isinstance(draft, dict):
        return None, ['creative_draft: expected an object']
    for key in ('source_basis', 'hook'):
        if not isinstance(draft.get(key), str) or not 0 < len(draft[key].strip()) <= 900:
            errors.append(f'creative_draft.{key}: missing or invalid text')
    for key in ('script', 'shots'):
        value = draft.get(key)
        if not isinstance(value, list) or len(value) != 3 or not all(isinstance(s, str) and 0 < len(s.strip()) <= 500 for s in value):
            errors.append(f'creative_draft.{key}: expected three short lines')
    if errors:
        return None, errors
    return {**{k: draft[k] for k in ('source_basis', 'hook', 'script', 'shots')},
            'candidate_id': result['candidate_id'], 'product': result['product'],
            'evidence_urls': result['evidence_urls'], 'review_status': 'pending',
            'cue_source': 'claude_metadata', 'video_viewed': False,
            'verified_trend': False}, []


def block_unsafe_ideas(result, trace):
    """Remove ideas that fail the content rules before anyone sees them."""
    draft = result.get('creative_draft')
    problems = guardrails.check_copy({'concept': result.get('adaptation_concept')})
    if draft:
        problems += guardrails.check_copy(draft)
        problems += guardrails.check_notes([draft['source_basis']])
    problems += guardrails.check_notes([result.get('reason'), result.get('next_step')])
    if not problems:
        return
    result['creative_draft'] = None
    result['adaptation_concept'] = ''
    if guardrails.check_notes([result.get('reason'), result.get('next_step')]):
        result['reason'] = 'Withheld by content guardrails.'
        result['next_step'] = 'Review the source manually.'
    result['validation_errors'].extend(problems)
    trace.append(f"Withheld unsafe idea for candidate {result['candidate_id']}: " + '; '.join(problems))


def assess_trends(packet, catalog, reviewer, trace, guardrails_enabled=True):
    candidates = packet['candidates']
    if not candidates:
        return []
    proposals = []
    if reviewer:
        try:
            proposals = reviewer({'trend_evidence': packet, 'products': catalog,
                'constraints': {'fixed_products': True, 'no_new_offers': True, 'no_video_viewing': True}})
            if not isinstance(proposals, list):
                raise ValueError('Trend reviewer returned an invalid list.')
        except ValueError as error:
            trace.append(str(error))
    names = {p['name'] for p in catalog}
    reviews = []
    for c in candidates:
        result = default_review(c)
        proposal = next((r for r in proposals if isinstance(r,dict) and r.get('candidate_id') == c['id']), None)
        if proposal:
            proposal = dict(proposal)
            if proposal.get('adaptation_concept') is None and proposal.get('decision') in ('watch','reject'):
                proposal['adaptation_concept'] = ''
            text_fields = ('reason','adaptation_concept','next_step')
            errors = validation_errors(proposal, c, names)
            result['validation_errors'] = errors
            if not errors:
                result.update({k: proposal[k] for k in (*text_fields,'decision','evidence_urls')})
                result['product'] = proposal.get('product')
                # Keep the display order, whatever order the model cited the links in.
                result['evidence_urls'] = [u for u in c['evidence_urls'] if u in proposal['evidence_urls']]
                result['review_mode'] = 'Model recommendation'
                if result['decision'] == 'adapt' and (c['blockers'] or not result['product']):
                    result['decision'] = 'watch'
                    result['reason'] += ' System check: adoption withheld until evidence/format review and an exact catalog product are available.'
                    trace.append('Downgraded unsupported adoption to watch.')
                draft, draft_errors = creative_draft(proposal, result)
                result['creative_draft'] = draft
                result['validation_errors'].extend(draft_errors)
                if guardrails_enabled:
                    block_unsafe_ideas(result, trace)
            else:
                trace.append(f"Rejected trend review {c['id']}: " + '; '.join(errors))
        else:
            result['validation_errors'] = ['No matching model review returned.' if reviewer else 'No model reviewer connected.']
        reviews.append(result)
    trace.append(f"Trend review: {sum(r['review_mode']=='Model recommendation' for r in reviews)} model recommendations; {sum(r['decision']=='adapt' for r in reviews)} eligible adaptations.")
    return reviews
