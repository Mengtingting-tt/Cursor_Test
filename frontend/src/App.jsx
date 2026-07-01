import { useEffect, useMemo, useRef, useState } from 'react';
import * as echarts from 'echarts';
import {
  createSession,
  fetchHealth,
  fetchMessages,
  fetchSchema,
  fetchSessions,
  queryChat,
} from './services/api';
import './styles.css';

const chartTypeLabels = {
  line: '折线图',
  bar: '柱状图',
  pie: '饼图',
  table: '表格',
};

const testQuestions = [
  '请查询各个产品类别的销售趋势，并按照销售额排序',
  '请分析各区域的销售额分布',
  '请给我最近7天的销售趋势',
  '请统计各产品的销售额排行',
];

function Sidebar({ sessions, activeSessionId, onSelectSession, onCreateSession, onOpenTestPage }) {
  return (
    <aside className="sidebar panel">
      <div className="sidebar-topbar">
        <div>
          <div className="app-brand">智能数据分析</div>
          <p>自然语言查询与可视化</p>
        </div>
        <button type="button" className="ghost-button" onClick={onOpenTestPage}>测试</button>
      </div>

      <button type="button" className="primary-button sidebar-new-chat" onClick={onCreateSession}>新建对话</button>

      <div className="sidebar-section-title">会话</div>
      <div className="session-list">
        {sessions.map((session) => (
          <button
            key={session.id}
            type="button"
            className={session.id === activeSessionId ? 'session-item active' : 'session-item'}
            onClick={() => onSelectSession(session.id)}
          >
            <strong>{session.title}</strong>
            <span>{session.updated_at ?? session.updatedAt}</span>
          </button>
        ))}
      </div>
    </aside>
  );
}

function ChatPanel({ messages, question, setQuestion, onSubmit, onClear, busy }) {
  const handleKeyDown = (event) => {
    if (event.key === 'Enter' && !event.shiftKey) {
      event.preventDefault();
      onSubmit();
    }
  };

  return (
    <section className="chat-panel panel">
      <div className="chat-hero">
        <div>
          <h2>开始提问</h2>
          <p>用自然语言查询销售、趋势、分布和排行。</p>
        </div>
        <div className="chat-hero-actions">
          <span className="subtle-pill">会话已连接</span>
          <span className="subtle-pill">支持自然语言</span>
        </div>
      </div>

      <div className="message-list">
        {messages.length > 0 ? (
          messages.map((message) => (
            <div key={message.id} className={message.role === 'user' ? 'message user' : 'message assistant'}>
              <span className="message-role">{message.role === 'user' ? '你' : '助手'}</span>
              <p>{message.content}</p>
            </div>
          ))
        ) : (
          <div className="empty-chat-state">
            <h3>还没有对话</h3>
            <p>输入一个问题开始分析，右侧会显示结果图表。</p>
          </div>
        )}
      </div>

      <form
        className="input-area"
        onSubmit={(event) => {
          event.preventDefault();
          onSubmit();
        }}
      >
        <textarea
          placeholder="输入你的自然语言问题，例如：请帮我分析上个月的销售趋势"
          rows="4"
          value={question}
          onChange={(event) => setQuestion(event.target.value)}
          onKeyDown={handleKeyDown}
        />
        <div className="input-actions">
          <button type="button" className="ghost-button" onClick={onClear}>清空</button>
          <button type="submit" className="primary-button" disabled={busy || !question.trim()}>
            {busy ? '执行中...' : '发送'}
          </button>
        </div>
        <p className="input-hint">支持按 <kbd>Enter</kbd> 发送，<kbd>Shift</kbd> + <kbd>Enter</kbd> 换行。</p>
      </form>
    </section>
  );
}

function ChartPanel({ chartState, rows }) {
  const chartRef = useRef(null);
  const chartInstanceRef = useRef(null);
  const [selectedType, setSelectedType] = useState(chartState.type ?? 'line');
  const columns = rows.length > 0 ? Object.keys(rows[0]) : chartState.payload?.columns ?? [];
  const dataset = chartState.payload?.dataset ?? rows.map((row) => ({
    name: row[chartState.payload?.x_field] ?? row[columns[0]],
    value: row[chartState.payload?.y_field] ?? row[columns[1]],
  }));
  const selectedLabel = chartTypeLabels[selectedType] ?? '图表';
  const chartHint = useMemo(() => {
    if (selectedType === 'pie') return '适合展示占比结构，建议数据量不要过大。';
    if (selectedType === 'table') return '适合查看明细数据，可直接复制或导出。';
    if (selectedType === 'line') return '适合展示时间趋势或连续变化。';
    return '适合展示分类对比或排序结果。';
  }, [selectedType]);
  const chartMetrics = useMemo(() => {
    const values = dataset.map((item) => Number(item.value) || 0);
    if (!values.length) return { total: 0, max: 0, min: 0 };
    return {
      total: values.reduce((sum, value) => sum + value, 0),
      max: Math.max(...values),
      min: Math.min(...values),
    };
  }, [dataset]);

  useEffect(() => {
    setSelectedType(chartState.type ?? 'line');
  }, [chartState.type]);

  useEffect(() => {
    if (!chartRef.current) return;

    if (selectedType === 'table') {
      if (chartInstanceRef.current) {
        chartInstanceRef.current.dispose();
        chartInstanceRef.current = null;
      }
      return;
    }

    if (!chartInstanceRef.current) {
      chartInstanceRef.current = echarts.init(chartRef.current);
    }

    const chart = chartInstanceRef.current;
    const colorPalette = ['#2563eb', '#7c3aed', '#0ea5e9', '#f97316', '#14b8a6', '#ef4444'];
    let option = {
      color: colorPalette,
      title: {
        text: chartState.title || '图表预览',
        left: 'center',
        textStyle: { fontSize: 14, fontWeight: 600 },
      },
      tooltip: {
        trigger: selectedType === 'pie' ? 'item' : 'axis',
        valueFormatter: (value) => Number(value).toLocaleString('zh-CN'),
      },
      legend: selectedType === 'pie' ? { bottom: 0, type: 'scroll' } : { top: 28, type: 'scroll' },
      grid: { left: 56, right: 28, top: 76, bottom: 56 },
    };

    if (selectedType === 'line' || selectedType === 'bar') {
      const xData = dataset.map((item) => item.name);
      const yData = dataset.map((item) => item.value);
      option = {
        ...option,
        xAxis: {
          type: 'category',
          data: xData,
          axisLabel: { rotate: xData.length > 6 ? 20 : 0 },
          name: chartState.payload?.x_field || '维度',
          nameLocation: 'middle',
          nameGap: 30,
        },
        yAxis: {
          type: 'value',
          name: chartState.payload?.y_field || '数值',
          nameLocation: 'middle',
          nameGap: 42,
          axisLabel: {
            formatter: (value) => Number(value).toLocaleString('zh-CN'),
          },
        },
        series: [
          {
            name: chartState.payload?.y_field || '数值',
            type: selectedType,
            data: yData,
            smooth: selectedType === 'line',
            areaStyle: selectedType === 'line' ? { opacity: 0.12 } : undefined,
            symbolSize: 8,
            emphasis: { focus: 'series' },
            label: {
              show: dataset.length <= 8,
              position: 'top',
              formatter: (params) => Number(params.value).toLocaleString('zh-CN'),
            },
          },
        ],
      };
    } else if (selectedType === 'pie') {
      option = {
        ...option,
        series: [
          {
            name: chartState.payload?.y_field || '数值',
            type: 'pie',
            radius: ['35%', '68%'],
            center: ['50%', '48%'],
            data: dataset.map((item) => ({ name: item.name, value: item.value })),
            label: {
              formatter: '{b}: {d}%\n{c}',
            },
            emphasis: {
              scale: true,
            },
          },
        ],
      };
    }

    chart.setOption(option, true);
    const resize = () => chart.resize();
    window.addEventListener('resize', resize);
    return () => window.removeEventListener('resize', resize);
  }, [chartState.title, dataset, selectedType]);

  function handleExportCSV() {
    if (!rows.length) return;
    const headers = columns;
    const csvRows = [
      headers.join(','),
      ...rows.map((row) => headers.map((header) => JSON.stringify(row[header] ?? '')).join(',')),
    ];
    const blob = new Blob([csvRows.join('\n')], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.download = `chart-data-${selectedType}.csv`;
    link.click();
    URL.revokeObjectURL(url);
  }

  return (
    <aside className="chart-panel panel">
      <div className="panel-header">
        <div>
          <h2>可视化图表</h2>
          <p>查询结果将实时渲染在这里</p>
        </div>
        <button type="button" className="ghost-button" onClick={handleExportCSV} disabled={!rows.length}>
          导出CSV
        </button>
      </div>

      <div className="chart-tabs">
        {Object.entries(chartTypeLabels).map(([type, label]) => (
          <button
            type="button"
            key={type}
            className={selectedType === type ? 'chart-tab active' : 'chart-tab'}
            onClick={() => setSelectedType(type)}
          >
            {label}
          </button>
        ))}
      </div>

      <div className="chart-subtitle">
        <strong>当前展示：{selectedLabel}</strong>
        <span>{chartHint}</span>
      </div>

      <div className="chart-placeholder">
        {selectedType === 'table' ? (
          <div className="table-view">
            <h3>{chartState.title || '表格预览'}</h3>
            {rows.length > 0 ? (
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      {columns.map((col) => (
                        <th key={col}>{col}</th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {rows.map((row, index) => (
                      <tr key={`${index}-${JSON.stringify(row)}`}>
                        {columns.map((col) => (
                          <td key={col}>{String(row[col] ?? '')}</td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <p>暂无表格数据</p>
            )}
          </div>
        ) : dataset.length > 0 ? (
          <div ref={chartRef} className="echarts-container" />
        ) : (
          <div className="empty-chart-state">
            <h3>暂无可展示的数据</h3>
            <p>请先执行一次查询，生成 chart_payload.dataset 后再切换图表类型。</p>
          </div>
        )}
      </div>

      <div className="chart-summary">
        <span>Rows: {rows.length}</span>
        <span>Columns: {columns.join('、') || '暂无'}</span>
        <span>Total: {chartMetrics.total.toLocaleString('zh-CN')}</span>
        <span>Max: {chartMetrics.max.toLocaleString('zh-CN')}</span>
      </div>
    </aside>
  );
}

function TestPage({ onBack, onPickQuestion, onRunQuestion, questionInput, setQuestionInput, lastResult, busy }) {
  const handleKeyDown = (event) => {
    if (event.key === 'Enter' && !event.shiftKey) {
      event.preventDefault();
      onRunQuestion();
    }
  };

  return (
    <div className="test-page panel">
      <div className="test-page-header">
        <div>
          <h2>测试页面</h2>
          <p>你可以在这里快速测试后端问答、SQL 生成和图表输出。</p>
        </div>
        <button type="button" className="ghost-button" onClick={onBack}>返回主界面</button>
      </div>

      <div className="test-grid">
        <section className="test-card">
          <h3>预置问题</h3>
          <div className="test-question-list">
            {testQuestions.map((item) => (
              <button key={item} type="button" className="test-question-item" onClick={() => onPickQuestion(item)}>
                {item}
              </button>
            ))}
          </div>
        </section>

        <section className="test-card">
          <h3>手动测试</h3>
          <textarea
            className="test-textarea"
            rows="6"
            value={questionInput}
            onChange={(event) => setQuestionInput(event.target.value)}
            onKeyDown={handleKeyDown}
            placeholder="输入你想测试的问题，按 Enter 或点击运行测试"
          />
          <div className="input-actions">
            <button type="button" className="ghost-button" onClick={() => setQuestionInput('')}>清空</button>
            <button type="button" className="primary-button" onClick={onRunQuestion} disabled={busy || !questionInput.trim()}>
              {busy ? '执行中...' : '运行测试'}
            </button>
          </div>
        </section>
      </div>

      <section className="test-card test-result-card">
        <h3>测试结果</h3>
        <pre className="test-result-pre">{lastResult ? JSON.stringify(lastResult, null, 2) : '暂无结果'}</pre>
      </section>
    </div>
  );
}

export default function App() {
  const [health, setHealth] = useState(null);
  const [sessions, setSessions] = useState([]);
  const [activeSessionId, setActiveSessionId] = useState('');
  const [messages, setMessages] = useState([]);
  const [schema, setSchema] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [question, setQuestion] = useState('');
  const [queryState, setQueryState] = useState({ label: '等待提问', sqlValid: false });
  const [chartState, setChartState] = useState({ type: 'table', title: '等待查询结果', payload: {} });
  const [rows, setRows] = useState([]);
  const [viewMode, setViewMode] = useState('main');
  const [testQuestion, setTestQuestion] = useState('');
  const [testBusy, setTestBusy] = useState(false);
  const [lastTestResult, setLastTestResult] = useState(null);

  useEffect(() => {
    let mounted = true;

    Promise.all([fetchHealth(), fetchSessions(), fetchSchema()])
      .then(([healthData, sessionData, schemaData]) => {
        if (!mounted) return;
        setHealth(healthData);
        setSessions(sessionData);
        setSchema(schemaData);
        const firstSession = sessionData[0];
        if (firstSession) {
          setActiveSessionId(firstSession.id);
        }
      })
      .catch((err) => {
        if (!mounted) return;
        setError(err.message);
      })
      .finally(() => {
        if (!mounted) return;
        setLoading(false);
      });

    return () => {
      mounted = false;
    };
  }, []);

  useEffect(() => {
    if (!activeSessionId) return;
    fetchMessages(activeSessionId)
      .then((data) => setMessages(data))
      .catch((err) => setError(err.message));
  }, [activeSessionId]);

  const schemaPreview = useMemo(() => {
    if (!schema?.tables?.length) return '暂无 schema';
    const names = schema.tables.map((table) => table.name);
    return names.slice(0, 2).join('、') + (names.length > 2 ? '...' : '');
  }, [schema]);

  async function handleCreateSession() {
    const session = await createSession(`新会话 ${sessions.length + 1}`);
    setSessions((prev) => [session, ...prev]);
    setActiveSessionId(session.id);
    setViewMode('main');
  }

  async function ensureSessionId() {
    if (activeSessionId) return activeSessionId;
    const session = await createSession('默认会话');
    setSessions((prev) => [session, ...prev]);
    setActiveSessionId(session.id);
    return session.id;
  }

  async function handleSubmit() {
    if (!question.trim()) return;
    try {
      const sessionId = await ensureSessionId();
      setError('');
      setQueryState({ label: '执行中', sqlValid: false });
      const result = await queryChat(sessionId, question.trim());
      setMessages(await fetchMessages(sessionId));
      setRows(result.rows ?? []);
      setChartState({
        type: result.chart_type ?? 'table',
        title: result.answer_text ?? '查询完成',
        payload: result.chart_payload ?? {},
      });
      setQueryState({ label: result.sql_valid ? '已完成' : '存在校验问题', sqlValid: result.sql_valid });
      setQuestion('');
      setSessions(await fetchSessions());
    } catch (err) {
      setQueryState({ label: '执行失败', sqlValid: false });
      setError(err.message);
    }
  }

  async function handleRunTestQuestion() {
    if (!testQuestion.trim()) return;
    setTestBusy(true);
    try {
      const sessionId = await ensureSessionId();
      setError('');
      const result = await queryChat(sessionId, testQuestion.trim());
      setLastTestResult(result);
      setMessages(await fetchMessages(sessionId));
      setRows(result.rows ?? []);
      setChartState({
        type: result.chart_type ?? 'table',
        title: result.answer_text ?? '查询完成',
        payload: result.chart_payload ?? {},
      });
      setSessions(await fetchSessions());
      setViewMode('main');
    } catch (err) {
      setLastTestResult({ error: err.message });
    } finally {
      setTestBusy(false);
    }
  }

  function handleOpenTestPage() {
    setViewMode('test');
  }

  function handlePickQuestion(item) {
    setTestQuestion(item);
  }

  function handleBackToMain() {
    setViewMode('main');
  }

  if (viewMode === 'test') {
    return (
      <div className="app-shell">
        <header className="app-header panel">
          <div>
            <h1>智能数据分析系统</h1>
            <p>测试页面：用于你自己快速验证问答、SQL 和图表返回。</p>
          </div>
        </header>

        <TestPage
          onBack={handleBackToMain}
          onPickQuestion={handlePickQuestion}
          onRunQuestion={handleRunTestQuestion}
          questionInput={testQuestion}
          setQuestionInput={setTestQuestion}
          lastResult={lastTestResult}
          busy={testBusy}
        />
      </div>
    );
  }

  return (
    <div className="app-shell">
      <header className="app-header panel">
        <div>
          <h1>智能数据分析系统</h1>
          <p>自然语言驱动的数据查询与可视化。</p>
        </div>
      </header>

      <main className="dashboard-grid">
        <Sidebar
          sessions={sessions}
          activeSessionId={activeSessionId}
          onSelectSession={setActiveSessionId}
          onCreateSession={handleCreateSession}
          onOpenTestPage={handleOpenTestPage}
        />
        <ChatPanel
          messages={messages}
          queryState={queryState}
          question={question}
          setQuestion={setQuestion}
          onSubmit={handleSubmit}
          onClear={() => setQuestion('')}
          schemaPreview={schemaPreview}
          busy={queryState.label === '执行中'}
        />
        <ChartPanel chartState={chartState} rows={rows} />
      </main>
    </div>
  );
}
