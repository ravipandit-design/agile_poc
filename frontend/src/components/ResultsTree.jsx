import { useState } from 'react'
import DetailModal from './DetailModal'

function TreeNode({ node, type, level = 0, parentInfo = null }) {
  const [isExpanded, setIsExpanded] = useState(true)
  const [isModalOpen, setIsModalOpen] = useState(false)

  const getIcon = () => {
    switch (type) {
      case 'epic':
        return '🟣'
      case 'story':
        return '🔵'
      case 'subtask':
        return '⚪'
      default:
        return '•'
    }
  }

  const getTypeLabel = () => {
    switch (type) {
      case 'epic':
        return 'EPIC'
      case 'story':
        return 'STORY'
      case 'subtask':
        return 'SUBTASK'
      default:
        return ''
    }
  }

  const getSyncStatus = () => {
    if (node.jira_key) {
      return (
        <span className="ml-2 text-xs font-semibold text-green-600">
          {node.jira_key}
        </span>
      )
    }
    return (
      <span className="ml-2 text-xs text-slate-400 italic">Pending Sync</span>
    )
  }

  const hasChildren =
    (type === 'epic' && node.stories?.length > 0) ||
    (type === 'story' && node.subtasks?.length > 0)

  const getChildrenInfo = () => {
    if (type === 'epic' && node.stories?.length > 0) {
      return `${node.stories.length} User Story${node.stories.length !== 1 ? 'ies' : ''}`
    }
    if (type === 'story' && node.subtasks?.length > 0) {
      return `${node.subtasks.length} Subtask${node.subtasks.length !== 1 ? 's' : ''}`
    }
    return null
  }

  const handleNodeClick = (e) => {
    // If clicking on expand/collapse, toggle expansion
    if (e.target.closest('.expand-toggle')) {
      console.log(`Toggling ${type} node: ${node.title}`)
      setIsExpanded(!isExpanded)
    } else {
      // Otherwise, open modal
      console.log(`Opening modal for ${type}: ${node.title}`)
      setIsModalOpen(true)
    }
  }

  return (
    <>
      <div className={`${level > 0 ? 'ml-6 mt-2' : ''}`}>
        <div
          className="flex items-center py-2 px-3 rounded-lg hover:bg-slate-50 cursor-pointer transition-colors"
          onClick={handleNodeClick}
        >
          <span className="mr-2 expand-toggle">
            {hasChildren ? (
              <span className="text-slate-600">
                {isExpanded ? '[-]' : '[+]'}
              </span>
            ) : (
              <span className="text-slate-300">[•]</span>
            )}
          </span>
          <span className="mr-2">{getIcon()}</span>
          <span className="text-xs font-semibold text-slate-500 mr-2">
            {getTypeLabel()}:
          </span>
          <span className="font-medium text-slate-800 flex-1">{node.title}</span>
          {getSyncStatus()}
        </div>

        {isExpanded && (
          <div className="ml-4 border-l-2 border-slate-200 pl-2">
            {type === 'epic' &&
              node.stories?.map((story, idx) => (
                <TreeNode
                  key={idx}
                  node={story}
                  type="story"
                  level={level + 1}
                  parentInfo={`Epic: ${node.title}`}
                />
              ))}
            {type === 'story' &&
              node.subtasks?.map((subtask, idx) => (
                <TreeNode
                  key={idx}
                  node={subtask}
                  type="subtask"
                  level={level + 1}
                  parentInfo={`Story: ${node.title}`}
                />
              ))}
          </div>
        )}
      </div>

      <DetailModal
        node={node}
        type={type}
        isOpen={isModalOpen}
        onClose={() => setIsModalOpen(false)}
        parentInfo={parentInfo}
        childrenInfo={getChildrenInfo()}
      />
    </>
  )
}

function ResultsTree({ data }) {
  if (!data || !data.epics || data.epics.length === 0) {
    console.log('ResultsTree: No data to display')
    return (
      <div className="text-center py-8 text-slate-500">
        No data to display
      </div>
    )
  }

  console.log(`ResultsTree: Rendering ${data.epics.length} epics`)
  return (
    <div className="space-y-2">
      {data.epics.map((epic, idx) => (
        <TreeNode key={idx} node={epic} type="epic" />
      ))}
    </div>
  )
}

export default ResultsTree

