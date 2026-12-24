import { useEffect, useState } from 'react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import { fetchArtifactContent } from '../api';
import type { ArtifactContent, ArtifactItem } from '../types';
import { formatTime } from '../utils';

export default function ArtifactViewer({ artifact }: { artifact: ArtifactItem }) {
  const [data, setData] = useState<ArtifactContent | null>(null);
  const [error, setError] = useState('');

  useEffect(() => {
    setData(null);
    setError('');
    fetchArtifactContent(artifact.id)
      .then(setData)
      .catch((e) => setError(String(e)));
  }, [artifact.id]);

  const isMarkdown = artifact.file_path.toLowerCase().endsWith('.md');

  return (
    <div className="artifact-viewer">
      <div className="viewer-actions">
        <span className="muted">{artifact.file_path}</span>
        <span className="viewer-time">
          登记于 <span className="time-chip">{formatTime(artifact.created_at)}</span>
        </span>
        <a
          className="btn btn-secondary btn-sm"
          href={`/api/v1/artifacts/${artifact.id}/download`}
        >
          下载源文件
        </a>
      </div>
      {error && <div className="error">{error}</div>}
      {!data && !error && <p className="muted">加载中…</p>}
      {data && !data.exists && <p className="muted">文件不存在：{data.file_path}</p>}
      {data && data.exists && data.content !== null && (
        isMarkdown ? (
          <div className="markdown">
            <ReactMarkdown remarkPlugins={[remarkGfm]}>{data.content}</ReactMarkdown>
          </div>
        ) : (
          <pre className="raw-content">{data.content}</pre>
        )
      )}
    </div>
  );
}
