import React, { useState } from 'react';
import {
  Box,
  Typography,
  Card,
  CardContent,
  Grid,
  Button,
  TextField,
  MenuItem,
  Alert,
  CircularProgress,
  Tabs,
  Tab,
  Chip,
  IconButton,
  Tooltip,
} from '@mui/material';
import SearchIcon from '@mui/icons-material/Search';
import ContentCopyIcon from '@mui/icons-material/ContentCopy';
import { searchCids, searchRecords } from '../api';

const SEARCH_QUERY_TYPES = [
  { value: 'RECORD_QUERY_TYPE_VERSION', label: 'Version pattern (e.g. v1.*)' },
  { value: 'RECORD_QUERY_TYPE_ANNOTATION', label: 'Annotation (e.g. env:prod)' },
  { value: 'RECORD_QUERY_TYPE_SKILL_NAME', label: 'Skill Name' },
  { value: 'RECORD_QUERY_TYPE_DOMAIN_NAME', label: 'Domain Name' },
  { value: 'RECORD_QUERY_TYPE_AUTHOR', label: 'Author' },
  { value: 'RECORD_QUERY_TYPE_NAME', label: 'Agent Name' },
  { value: 'RECORD_QUERY_TYPE_DESCRIPTION', label: 'Description keyword' },
];

export const SearchView: React.FC = () => {
  const [activeTab, setActiveTab] = useState(0);

  // Search CIDs
  const [cidQueryType, setCidQueryType] = useState('RECORD_QUERY_TYPE_VERSION');
  const [cidQueryValue, setCidQueryValue] = useState('');
  const [cidLimit, setCidLimit] = useState(10);
  const [cidsResult, setCidsResult] = useState<string[] | null>(null);
  const [cidLoading, setCidLoading] = useState(false);
  const [cidError, setCidError] = useState<string | null>(null);

  // Search Full Records
  const [recQueryType, setRecQueryType] = useState('RECORD_QUERY_TYPE_ANNOTATION');
  const [recQueryValue, setRecQueryValue] = useState('');
  const [recFreeText, setRecFreeText] = useState('');
  const [recLimit, setRecLimit] = useState(10);
  const [recordsResult, setRecordsResult] = useState<any[] | null>(null);
  const [recLoading, setRecLoading] = useState(false);
  const [recError, setRecError] = useState<string | null>(null);

  const handleSearchCids = async () => {
    setCidLoading(true);
    setCidError(null);
    try {
      const queries = cidQueryValue.trim()
        ? [{ type: cidQueryType, value: cidQueryValue.trim() }]
        : [];
      const res = await searchCids(queries, undefined, cidLimit);
      setCidsResult(res.cids || []);
    } catch (e: any) {
      setCidError(e.response?.data?.detail || 'Search CIDs failed.');
    } finally {
      setCidLoading(false);
    }
  };

  const handleSearchRecords = async () => {
    setRecLoading(true);
    setRecError(null);
    try {
      const queries = recQueryValue.trim()
        ? [{ type: recQueryType, value: recQueryValue.trim() }]
        : [];
      const res = await searchRecords(queries, recFreeText.trim() || undefined, recLimit);
      setRecordsResult(res.records || []);
    } catch (e: any) {
      setRecError(e.response?.data?.detail || 'Search records failed.');
    } finally {
      setRecLoading(false);
    }
  };

  return (
    <Box>
      <Box sx={{ mb: 3 }}>
        <Typography variant="h5" gutterBottom sx={{ fontWeight: 700 }}>
          Directory Search Engine
        </Typography>
        <Typography variant="body2" color="text.secondary">
          Perform structured semantic and faceted queries over agent versions, capabilities, annotations, and metadata.
        </Typography>
      </Box>

      <Tabs
        value={activeTab}
        onChange={(_, val) => setActiveTab(val)}
        sx={{ mb: 3, borderBottom: 1, borderColor: 'divider' }}
      >
        <Tab label="Search CIDs (Lightweight)" />
        <Tab label="Search Records (Full Content)" />
      </Tabs>

      {/* Tab 0: Search CIDs */}
      {activeTab === 0 && (
        <Card>
          <CardContent>
            <Typography variant="subtitle1" gutterBottom sx={{ fontWeight: 700 }}>
              Fast CID Query
            </Typography>
            <Typography variant="body2" color="text.secondary" sx={{ mb: 3 }}>
              Returns only the Content Identifiers (CIDs) matching your filter. Use this for lightweight discovery before fetching full records.
            </Typography>

            {cidError && <Alert severity="error" sx={{ mb: 2 }}>{cidError}</Alert>}

            <Grid container spacing={2} sx={{ mb: 3 }}>
              <Grid size={{ xs: 12, sm: 4 }}>
                <TextField
                  select
                  fullWidth
                  size="small"
                  label="Filter Type"
                  value={cidQueryType}
                  onChange={(e) => setCidQueryType(e.target.value)}
                >
                  {SEARCH_QUERY_TYPES.map((t) => (
                    <MenuItem key={t.value} value={t.value}>
                      {t.label}
                    </MenuItem>
                  ))}
                </TextField>
              </Grid>
              <Grid size={{ xs: 12, sm: 5 }}>
                <TextField
                  fullWidth
                  size="small"
                  label="Filter Value"
                  value={cidQueryValue}
                  onChange={(e) => setCidQueryValue(e.target.value)}
                  placeholder="e.g. v1.*"
                />
              </Grid>
              <Grid size={{ xs: 12, sm: 3 }}>
                <TextField
                  fullWidth
                  type="number"
                  size="small"
                  label="Limit"
                  value={cidLimit}
                  onChange={(e) => setCidLimit(Number(e.target.value))}
                />
              </Grid>
            </Grid>

            <Button
              variant="contained"
              startIcon={cidLoading ? <CircularProgress size={16} color="inherit" /> : <SearchIcon />}
              onClick={handleSearchCids}
              disabled={cidLoading}
              sx={{ mb: 3 }}
            >
              Search CIDs
            </Button>

            {cidsResult && (
              <Box>
                <Typography variant="subtitle2" gutterBottom sx={{ fontWeight: 700 }}>
                  Matching CIDs ({cidsResult.length})
                </Typography>
                {cidsResult.length === 0 ? (
                  <Typography variant="body2" color="text.secondary">
                    No CIDs matched your query.
                  </Typography>
                ) : (
                  <Box sx={{ display: 'flex', flexDirection: 'column', gap: 1 }}>
                    {cidsResult.map((cid) => (
                      <Box
                        key={cid}
                        sx={{
                          p: 1.5,
                          borderRadius: 1,
                          backgroundColor: (theme) =>
                            theme.palette.mode === 'dark' ? '#0f172a' : '#f8fafc',
                          border: '1px solid rgba(255,255,255,0.06)',
                          display: 'flex',
                          alignItems: 'center',
                          justifyContent: 'space-between',
                        }}
                      >
                        <code style={{ fontSize: '0.85rem' }}>{cid}</code>
                        <Tooltip title="Copy CID">
                          <IconButton size="small" onClick={() => navigator.clipboard.writeText(cid)}>
                            <ContentCopyIcon fontSize="small" />
                          </IconButton>
                        </Tooltip>
                      </Box>
                    ))}
                  </Box>
                )}
              </Box>
            )}
          </CardContent>
        </Card>
      )}

      {/* Tab 1: Search Records */}
      {activeTab === 1 && (
        <Card>
          <CardContent>
            <Typography variant="subtitle1" gutterBottom sx={{ fontWeight: 700 }}>
              Full-Text Record Search
            </Typography>
            <Typography variant="body2" color="text.secondary" sx={{ mb: 3 }}>
              Queries the Directory and returns complete OASF record documents including skills, modules, and locators.
            </Typography>

            {recError && <Alert severity="error" sx={{ mb: 2 }}>{recError}</Alert>}

            <Grid container spacing={2} sx={{ mb: 3 }}>
              <Grid size={{ xs: 12, sm: 4 }}>
                <TextField
                  select
                  fullWidth
                  size="small"
                  label="Filter Type"
                  value={recQueryType}
                  onChange={(e) => setRecQueryType(e.target.value)}
                >
                  {SEARCH_QUERY_TYPES.map((t) => (
                    <MenuItem key={t.value} value={t.value}>
                      {t.label}
                    </MenuItem>
                  ))}
                </TextField>
              </Grid>
              <Grid size={{ xs: 12, sm: 5 }}>
                <TextField
                  fullWidth
                  size="small"
                  label="Typed Filter Value"
                  value={recQueryValue}
                  onChange={(e) => setRecQueryValue(e.target.value)}
                />
              </Grid>
              <Grid size={{ xs: 12, sm: 3 }}>
                <TextField
                  fullWidth
                  type="number"
                  size="small"
                  label="Limit"
                  value={recLimit}
                  onChange={(e) => setRecLimit(Number(e.target.value))}
                />
              </Grid>
              <Grid size={{ xs: 12 }}>
                <TextField
                  fullWidth
                  size="small"
                  label="Free-Text Query (Optional)"
                  placeholder="e.g. autonomous reviewer agent"
                  value={recFreeText}
                  onChange={(e) => setRecFreeText(e.target.value)}
                />
              </Grid>
            </Grid>

            <Button
              variant="contained"
              color="secondary"
              startIcon={recLoading ? <CircularProgress size={16} color="inherit" /> : <SearchIcon />}
              onClick={handleSearchRecords}
              disabled={recLoading}
              sx={{ mb: 3 }}
            >
              Search Records
            </Button>

            {recordsResult && (
              <Box>
                <Typography variant="subtitle2" gutterBottom sx={{ fontWeight: 700 }}>
                  Matching Records ({recordsResult.length})
                </Typography>
                {recordsResult.length === 0 ? (
                  <Typography variant="body2" color="text.secondary">
                    No records found matching criteria.
                  </Typography>
                ) : (
                  <Box sx={{ display: 'flex', flexDirection: 'column', gap: 2 }}>
                    {recordsResult.map((rec, i) => (
                      <Card key={i} variant="outlined">
                        <CardContent>
                          <Box sx={{ display: 'flex', justifyContent: 'space-between', mb: 1 }}>
                            <Typography variant="subtitle1" sx={{ fontWeight: 700 }}>
                              {rec.name || `Record #${i + 1}`}
                            </Typography>
                            {rec.version && <Chip label={rec.version} size="small" />}
                          </Box>
                          <Typography variant="body2" color="text.secondary" sx={{ mb: 1 }}>
                            {rec.description || 'No description provided'}
                          </Typography>
                          <Box
                            sx={{
                              p: 1.5,
                              borderRadius: 1,
                              backgroundColor: (theme) =>
                                theme.palette.mode === 'dark' ? '#0f172a' : '#f8fafc',
                              overflowX: 'auto',
                            }}
                          >
                            <pre style={{ margin: 0, fontSize: '0.8rem' }}>
                              {JSON.stringify(rec, null, 2)}
                            </pre>
                          </Box>
                        </CardContent>
                      </Card>
                    ))}
                  </Box>
                )}
              </Box>
            )}
          </CardContent>
        </Card>
      )}
    </Box>
  );
};
