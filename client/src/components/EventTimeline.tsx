import type { EventItem } from '../types';
import { eventTypeLabel, formatTime } from '../utils';

export default function EventTimeline({ events }: { events: EventItem[] }) {
  if (events.length === 0) return <p className="muted">暂无事件</p>;
  return (
    <ul className="timeline">
      {events.map((e) => (
        <li key={e.id} className={`severity-${e.severity}`}>
          <span className="timeline-head">
            <span className={`severity-dot severity-${e.severity}`} />
            <span className="time time-chip">{formatTime(e.created_at)}</span>
            <span className="event-type" title={e.event_type}>
              {eventTypeLabel(e.event_type)}
            </span>
          </span>
          <span className="timeline-msg">{e.message}</span>
        </li>
      ))}
    </ul>
  );
}
