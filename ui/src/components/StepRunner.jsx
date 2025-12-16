import React, { useState } from 'react';
import { Play, ChevronRight, CheckCircle, Circle, Loader, XCircle, FileVideo } from 'lucide-react';
import pythonBridge from '../utils/pythonBridge';
import MovieTitleDialog from './MovieTitleDialog';

const STEPS = [
  {
    id: 'audio',
    name: 'Audio Transcription',
    description: 'Extract speech + optimize transcript',
    icon: '🎤'
  },
  {
    id: 'video',
    name: 'Video Indexer',
    description: 'Detect scenes + CLIP embeddings',
    icon: '🎬'
  },
  {
    id: 'scene',
    name: 'Scene Analysis',
    description: 'Analyze frames + expand coverage',
    icon: '🎨'
  },
  {
    id: 'matcher',
    name: 'Smart Matcher',
    description: 'Match phrases to frames with AI',
    icon: '🧠'
  }
];

export default function StepRunner({ projectName, projectStatus, onLog, onStatusUpdate }) {
  const [runningStep, setRunningStep] = useState(null);
  const [runningFull, setRunningFull] = useState(false);
  const [exporting, setExporting] = useState(false);
  const [showMovieTitleDialog, setShowMovieTitleDialog] = useState(false);
  const [pendingStep, setPendingStep] = useState(null);

  const getStepStatus = (stepId) => {
    if (!projectStatus) return 'idle';
    
    const statusMap = {
      audio: projectStatus.has_transcript,
      video: projectStatus.has_frames && projectStatus.has_embeddings,
      scene: projectStatus.has_characters,
      matcher: projectStatus.has_edit_plan
    };
    
    if (runningStep === stepId || (runningFull && !statusMap[stepId])) {
      return 'running';
    }
    
    return statusMap[stepId] ? 'completed' : 'idle';
  };

  const StatusIcon = ({ status }) => {
    switch (status) {
      case 'completed':
        return <CheckCircle className="w-5 h-5 text-green-500" />;
      case 'running':
        return <Loader className="w-5 h-5 text-blue-500 animate-spin" />;
      case 'error':
        return <XCircle className="w-5 h-5 text-red-500" />;
      default:
        return <Circle className="w-5 h-5 text-gray-500" />;
    }
  };

  const runFullPipeline = async () => {
    try {
      setRunningFull(true);
      onLog('🚀 Starting full pipeline...', 'info');
      
      const result = await pythonBridge.runPipeline(projectName, false);
      
      if (result.success) {
        onLog('✅ Pipeline started successfully', 'success');
        
        // Simulate progress updates (in real app, use WebSocket or polling)
        const checkInterval = setInterval(async () => {
          await onStatusUpdate();
          
          // Check if all steps completed
          const allCompleted = STEPS.every(step => getStepStatus(step.id) === 'completed');
          if (allCompleted) {
            clearInterval(checkInterval);
            setRunningFull(false);
            onLog('🎉 Pipeline completed!', 'success');
          }
        }, 2000);
      }
    } catch (err) {
      onLog(`❌ Pipeline failed: ${err.message}`, 'error');
      setRunningFull(false);
    }
  };

  const runSingleStep = async (stepId, movieTitle = null) => {
    try {
      // Если scene analysis step и нет movie title, показываем диалог
      if (stepId === 'scene' && !movieTitle) {
        setPendingStep(stepId);
        setShowMovieTitleDialog(true);
        return;
      }

      setRunningStep(stepId);
      const step = STEPS.find(s => s.id === stepId);
      onLog(`⏳ Running ${step.name}...`, 'info');
      
      const result = await pythonBridge.runStep(stepId, projectName, movieTitle);
      
      if (result.success) {
        onLog(`✅ ${step.name} completed`, 'success');
        
        // 🔥 АВТОМАТИЧЕСКИЙ ФИКС после Video Indexer
        if (stepId === 'video') {
          onLog('🔧 Fixing scene timings...', 'info');
          
          try {
            // null = использовать дефолтный offset 0.2s
            const fixResult = await pythonBridge.fixSceneTimings(projectName, null);
            
            if (fixResult.success) {
              const { fixed, total } = fixResult.stats;
              onLog(`✅ Scene timings fixed: ${fixed}/${total} scenes`, 'success');
            }
          } catch (err) {
            // Не критично - продолжаем работу
            onLog(`⚠️ Timing fix warning: ${err.message}`, 'warning');
          }
        }
        
        // Обновляем статус
        setTimeout(async () => {
          await onStatusUpdate();
          setRunningStep(null);
        }, 1000);
      }
    } catch (err) {
      const errorMsg = err.message || 'Unknown error';
      
      // Проверяем если нужен movie title
      if (errorMsg.includes('Movie title is required')) {
        setPendingStep(stepId);
        setShowMovieTitleDialog(true);
      } else {
        onLog(`❌ ${STEPS.find(s => s.id === stepId)?.name} failed: ${errorMsg}`, 'error');
        setRunningStep(null);
      }
    }
  };

  const handleMovieTitleSubmit = (title) => {
    setShowMovieTitleDialog(false);
    const stepId = pendingStep;
    setPendingStep(null);
    
    if (stepId) {
      runSingleStep(stepId, title);
    }
  };

  const handleExport = async () => {
    try {
      setExporting(true);
      onLog('📝 Exporting to XML...', 'info');
      
      const result = await pythonBridge.exportXML(projectName);
      
      if (result.success) {
        onLog('✅ XML export completed', 'success');
      }
    } catch (err) {
      onLog(`❌ Export failed: ${err.message}`, 'error');
    } finally {
      setExporting(false);
    }
  };

  const canExport = projectStatus?.has_edit_plan && !runningFull && !runningStep;

  return (
    <div className="space-y-4">
      {/* Movie Title Dialog */}
      {showMovieTitleDialog && (
        <MovieTitleDialog
          onSubmit={handleMovieTitleSubmit}
          onCancel={() => {
            setShowMovieTitleDialog(false);
            setPendingStep(null);
          }}
        />
      )}

      {/* Start Full Pipeline */}
      <div className="bg-gray-800 p-6 rounded-lg">
        <button
          onClick={runFullPipeline}
          disabled={runningFull || runningStep}
          className="w-full flex items-center justify-center gap-3 px-6 py-4 bg-blue-600 hover:bg-blue-700 disabled:bg-gray-700 disabled:text-gray-500 rounded-lg font-medium transition text-lg disabled:cursor-not-allowed"
        >
          <Play className="w-6 h-6" />
          {runningFull ? 'Running Pipeline...' : 'Start Sculptor'}
        </button>
      </div>

      {/* Manual Steps */}
      <div className="bg-gray-800 p-6 rounded-lg">
        <div className="flex items-center gap-2 mb-4">
          <ChevronRight className="w-5 h-5 text-gray-400" />
          <h3 className="text-lg font-semibold">Start Manually</h3>
        </div>
        
        <div className="space-y-3">
          {STEPS.map(step => {
            const status = getStepStatus(step.id);
            const isRunning = status === 'running';
            const isDisabled = runningFull || (runningStep && runningStep !== step.id);
            
            return (
              <div key={step.id} className="space-y-2">
                <button
                  onClick={() => runSingleStep(step.id)}
                  disabled={isDisabled || isRunning}
                  className="w-full flex items-center justify-between px-4 py-3 bg-gray-700 hover:bg-gray-600 disabled:bg-gray-750 disabled:cursor-not-allowed rounded-lg transition group"
                >
                  <div className="flex items-center gap-3">
                    <StatusIcon status={status} />
                    <div className="text-left">
                      <div className="font-medium flex items-center gap-2">
                        <span>{step.icon}</span>
                        <span>{step.name}</span>
                      </div>
                      <div className="text-xs text-gray-400">{step.description}</div>
                    </div>
                  </div>
                  {isRunning && (
                    <span className="text-sm text-blue-400 animate-pulse">Running...</span>
                  )}
                </button>
                
                {isRunning && (
                  <div className="h-1 bg-gray-700 rounded-full overflow-hidden">
                    <div className="h-full bg-blue-500 animate-pulse" style={{ width: '100%' }} />
                  </div>
                )}
              </div>
            );
          })}
        </div>
      </div>

      {/* Export to XML */}
      <div className="bg-gray-800 p-6 rounded-lg">
        <button
          onClick={handleExport}
          disabled={!canExport || exporting}
          className="w-full flex items-center justify-center gap-3 px-6 py-3 bg-blue-600 hover:bg-blue-700 disabled:bg-gray-700 disabled:text-gray-500 rounded-lg font-medium transition disabled:cursor-not-allowed"
        >
          <FileVideo className="w-5 h-5" />
          {exporting ? 'Exporting...' : 'Export to XML'}
        </button>
        {!canExport && (
          <p className="text-xs text-gray-500 mt-2 text-center">
            Complete all steps first
          </p>
        )}
      </div>
    </div>
  );
}