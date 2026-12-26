"""Public completeness checks shared by delivery verification and recovery."""
import copy
from datetime import datetime
from backend.schedule_gate import PARIS

def complete_reader(payload):
    from backend.automation import normalize_sections
    try:
        normalized=normalize_sections(copy.deepcopy(payload))
        counts=[len(s['items']) for s in normalized['sections']]
        return counts[0]>=5 and counts[1]>=4 and counts[2]>=1 and counts[3]>=1 and counts[5]>=5 and counts[6]==2
    except (ValueError,TypeError,KeyError):return False

def current_publication(row,now):
    try:
        today=now.astimezone(PARIS).date().isoformat()
        stamp=datetime.fromisoformat(row['published_at'].replace('Z','+00:00'))
        return row.get('edition_date')==today and stamp.tzinfo is not None and stamp<=now and stamp.astimezone(PARIS).date().isoformat()==today and complete_reader(row['payload'])
    except (ValueError,TypeError,KeyError,AttributeError):return False
