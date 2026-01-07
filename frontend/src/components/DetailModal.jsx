import { useEffect } from 'react'

function DetailModal({ node, type, isOpen, onClose, parentInfo, childrenInfo }) {
  useEffect(() => {
    if (isOpen) {
      document.body.style.overflow = 'hidden'
    } else {
      document.body.style.overflow = 'unset'
    }
    return () => {
      document.body.style.overflow = 'unset'
    }
  }, [isOpen])

  if (!isOpen) return null

  const getTypeLabel = () => {
    switch (type) {
      case 'epic':
        return 'Epic'
      case 'story':
        return 'User Story'
      case 'subtask':
        return 'Subtask'
      default:
        return 'Item'
    }
  }

  const getTypeColor = () => {
    switch (type) {
      case 'epic':
        return 'bg-purple-100 text-purple-800'
      case 'story':
        return 'bg-blue-100 text-blue-800'
      case 'subtask':
        return 'bg-gray-100 text-gray-800'
      default:
        return 'bg-slate-100 text-slate-800'
    }
  }

  return (
    <div
      className="fixed inset-0 bg-black bg-opacity-50 flex items-center justify-center z-50 p-4"
      onClick={onClose}
    >
      <div
        className="bg-white rounded-lg shadow-xl max-w-3xl w-full max-h-[90vh] overflow-y-auto"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Header */}
        <div className="sticky top-0 bg-white border-b border-slate-200 px-6 py-4 flex items-center justify-between">
          <div className="flex items-center gap-3">
            <span className={`px-3 py-1 rounded-full text-xs font-semibold ${getTypeColor()}`}>
              {getTypeLabel()}
            </span>
            <h2 className="text-2xl font-bold text-slate-800">{node.title}</h2>
          </div>
          <button
            onClick={onClose}
            className="text-slate-400 hover:text-slate-600 text-2xl font-bold"
          >
            ×
          </button>
        </div>

        {/* Content */}
        <div className="px-6 py-4 space-y-6">
          {/* Hierarchy Context */}
          {(parentInfo || childrenInfo) && (
            <div className="bg-slate-50 rounded-lg p-4 border border-slate-200">
              <h3 className="font-semibold text-slate-700 mb-2">Hierarchy Context</h3>
              <div className="space-y-1 text-sm">
                {parentInfo && (
                  <div>
                    <span className="font-medium">Parent:</span>{' '}
                    <span className="text-slate-600">{parentInfo}</span>
                  </div>
                )}
                {childrenInfo && (
                  <div>
                    <span className="font-medium">Children:</span>{' '}
                    <span className="text-slate-600">{childrenInfo}</span>
                  </div>
                )}
              </div>
            </div>
          )}

          {/* Description */}
          {node.description && (
            <div>
              <h3 className="font-semibold text-slate-700 mb-2">Description</h3>
              <p className="text-slate-600 whitespace-pre-wrap">{node.description}</p>
            </div>
          )}

          {/* Focus Area (Epic) */}
          {node.focus_area && (
            <div>
              <h3 className="font-semibold text-slate-700 mb-2">Focus Area</h3>
              <p className="text-slate-600">{node.focus_area}</p>
            </div>
          )}

          {/* Definition of Done (Story) */}
          {node.definition_of_done && (
            <div>
              <h3 className="font-semibold text-slate-700 mb-2">Definition of Done</h3>
              <p className="text-slate-600 whitespace-pre-wrap">{node.definition_of_done}</p>
            </div>
          )}

          {/* User Personas (Story) */}
          {node.user_personas && (
            <div>
              <h3 className="font-semibold text-slate-700 mb-2">User Personas</h3>
              <p className="text-slate-600 whitespace-pre-wrap">{node.user_personas}</p>
            </div>
          )}

          {/* Acceptance Criteria (Story) */}
          {node.acceptance_criteria && node.acceptance_criteria.length > 0 && (
            <div>
              <h3 className="font-semibold text-slate-700 mb-2">Acceptance Criteria</h3>
              <ul className="list-disc list-inside space-y-1 text-slate-600">
                {node.acceptance_criteria.map((criteria, idx) => (
                  <li key={idx}>{criteria}</li>
                ))}
              </ul>
            </div>
          )}

          {/* Technical Details (Subtask) */}
          {node.technical_details && (
            <div>
              <h3 className="font-semibold text-slate-700 mb-2">Technical Details</h3>
              <p className="text-slate-600 whitespace-pre-wrap">{node.technical_details}</p>
            </div>
          )}

          {/* Jira Key */}
          {node.jira_key && (
            <div className="bg-green-50 border border-green-200 rounded-lg p-4">
              <h3 className="font-semibold text-green-800 mb-1">Jira Issue</h3>
              <p className="text-green-700 font-mono font-semibold">{node.jira_key}</p>
            </div>
          )}
        </div>

        {/* Footer */}
        <div className="sticky bottom-0 bg-slate-50 border-t border-slate-200 px-6 py-4 flex justify-end">
          <button
            onClick={onClose}
            className="bg-blue-600 hover:bg-blue-700 text-white font-semibold py-2 px-6 rounded-lg transition-colors"
          >
            Close
          </button>
        </div>
      </div>
    </div>
  )
}

export default DetailModal

