import { useEffect, useState } from 'react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import { fetchArtifactContent } from '../api';
import type { ArtifactContent, ArtifactItem } from '../types';
import { formatTime } from '../utils';

const IMAGE_EXTS = ['.png', '.jpg', '.jpeg', '.gif', '.webp', '.svg'];

export default function ArtifactViewer({ artifact }: { artifact: ArtifactItem }) {
  const [data, setData] = useState<ArtifactContent | null>(null);
  const [error, setError] = useState('');
  const [imgError, setImgError] = useState(false);

  const lowerPath = artifact.file_path.toLowerCase();
  const isImage = IMAGE_EXTS.some((ext) => lowerPath.endsWith(ext));
  const isMarkdown = lowerPath.endsWith('.md');

  useEffect(() => {
    setImgError(false);
    if (isImage) {
      setData(null);
      setError('');
      return;
    }
    setData(null);
    setError('');
    fetchArtifactContent(artifact.id)
      .then(setData)
      .catch((e) => setError(String(e)));
  }, [artifact.id, isImage]);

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
      {isImage ? (
        imgError ? (
          <p className="muted">图片加载失败：{artifact.file_path}</p>
        ) : (
          <div className="artifact-image-wrap">
            <img
              className="artifact-image"
              src={`/api/v1/artifacts/${artifact.id}/download?inline=true`}
              alt={artifact.document_name}
              onError={() => setImgError(true)}
            />
          </div>
        )
      ) : (
        <>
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
        </>
      )}
    </div>
  );
}
