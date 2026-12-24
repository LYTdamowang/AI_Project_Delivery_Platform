import { useEffect, useState } from 'react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import { fetchArtifactContent } from '../api';
import type { ArtifactContent, ArtifactItem } from '../types';

export default function ArtifactViewer({
  artifact,
  onClose,
}: {
  artifact: ArtifactItem;
  onClose: () => void;
}) {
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
      <div className="viewer-header">
        <strong>{artifact.document_name}</strong>
        <span className="muted">{artifact.file_path}</span>
        <a
          className="btn btn-secondary btn-sm"
          href={`/api/v1/artifacts/${artifact.id}/download`}
          style={{ marginLeft: 'auto' }}
        >
          下载源文件
        </a>
        <button className="btn btn-secondary btn-sm" onClick={onClose} style={{ marginLeft: 0 }}>
          关闭
        </button>
      </div>
      {error && <div className="error">{error}</div>}
      {!data && !error && <p>加载中…</p>}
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
